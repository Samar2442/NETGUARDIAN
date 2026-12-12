import difflib
import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.engines.blast_radius.blast_radius_engine import BlastRadiusEngine
from app.models import (
    AuditLog,
    ConfigSnapshot,
    Device,
    DeviceConnectionProfile,
    Route,
    VLAN,
)

VALID_ENVIRONMENTS = {"SIMULATION", "LAB", "PRODUCTION"}
VALID_CONFIG_TYPES = {"running-config", "startup-config", "baseline"}

_SECRET_PATTERNS = [
    (re.compile(r"^(\s*enable\s+(?:secret|password)\s+(?:\d+\s+)?)(.+)$", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"^(\s*username\s+\S+.*?\s+(?:secret|password)\s+(?:\d+\s+)?)(.+)$", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"^(\s*snmp-server\s+community\s+)(\S+)(.*)$", re.IGNORECASE), r"\1[REDACTED]\3"),
    (re.compile(r"^(\s*snmp-server\s+user\s+\S+.*?\s+(?:auth|priv)\s+\S+\s+)(\S+)(.*)$", re.IGNORECASE), r"\1[REDACTED]\3"),
    (re.compile(r"^(\s*(?:tacacs-server|radius-server)\s+key\s+(?:\d+\s+)?)(.+)$", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"^(\s*crypto\s+isakmp\s+key\s+)(\S+)(.*)$", re.IGNORECASE), r"\1[REDACTED]\3"),
    (re.compile(r"^(\s*(?:password|secret|key-string|pre-shared-key)\s+(?:\d+\s+)?)(.+)$", re.IGNORECASE), r"\1[REDACTED]"),
]


class ConfigManagementError(Exception):
    """Base error for configuration backup and versioning."""
    pass


class EnvironmentIsolationError(ConfigManagementError):
    """Raised when an operation violates SIMULATION/LAB/PRODUCTION isolation."""
    pass


def redact_sensitive_config(raw_text: str) -> str:
    """Redact passwords, secrets, SNMP communities, and private keys for safe viewing."""
    if not raw_text:
        return ""
    out_lines: List[str] = []
    in_private_key = False
    for line in raw_text.splitlines():
        if re.search(r"BEGIN\s+(?:RSA|EC|DSA|OPENSSH|ENCRYPTED)?\s*PRIVATE\s+KEY", line, re.IGNORECASE):
            in_private_key = True
            out_lines.append("[REDACTED PRIVATE KEY BLOCK]")
            continue
        if in_private_key:
            if re.search(r"END\s+(?:RSA|EC|DSA|OPENSSH|ENCRYPTED)?\s*PRIVATE\s+KEY", line, re.IGNORECASE):
                in_private_key = False
            continue

        redacted = line
        for pat, repl in _SECRET_PATTERNS:
            if pat.match(redacted):
                redacted = pat.sub(repl, redacted)
                break
        out_lines.append(redacted)
    return "\n".join(out_lines)


def compute_config_hash(content: str) -> str:
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()


def _extract_sections(lines: List[str]) -> List[str]:
    sections: List[str] = []
    for line in lines:
        s = line.strip()
        if s.startswith("interface ") or s.startswith("router ") or s.startswith("vlan ") or s.startswith("ip access-list"):
            if s not in sections:
                sections.append(s)
    return sections


class ConfigManagementService:
    """
    Enterprise Configuration Backup, Versioning, Comparison & Restore Preparation.
    Reuses ConfigSnapshot, DeviceConnectionProfile, BlastRadiusEngine, and AuditLog.
    """

    @staticmethod
    def generate_simulated_config(db: Session, device: Device) -> str:
        """Build deterministic Cisco IOS running-config representation from real DB state."""
        lines = [
            "!",
            f"! Simulated Configuration Snapshot for {device.hostname} ({device.device_type})",
            f"hostname {device.hostname}",
            "!",
            "ip ssh version 2",
            "service password-encryption",
            "!",
        ]

        # VLAN definitions for switches
        if device.device_type in {"l3_switch", "l2_switch", "access_switch"}:
            vlans = db.query(VLAN).order_by(VLAN.vlan_id.asc()).all()
            for v in vlans:
                lines.append(f"vlan {v.vlan_id}")
                lines.append(f" name {v.name}")
            lines.append("!")

        # Interfaces
        for iface in sorted(device.interfaces or [], key=lambda x: x.name):
            lines.append(f"interface {iface.name}")
            if iface.description:
                lines.append(f" description {iface.description}")
            if iface.ip_address and iface.subnet_mask:
                lines.append(f" ip address {iface.ip_address} {iface.subnet_mask}")
            if iface.mode == "trunk":
                lines.append(" switchport mode trunk")
                if iface.allowed_vlans:
                    lines.append(f" switchport trunk allowed vlan {iface.allowed_vlans}")
            elif iface.mode == "access":
                lines.append(" switchport mode access")
                if iface.access_vlan:
                    lines.append(f" switchport access vlan {iface.access_vlan}")
            if iface.admin_status == "down":
                lines.append(" shutdown")
            else:
                lines.append(" no shutdown")
            lines.append("!")

        # Static/dynamic routes
        routes = db.query(Route).filter(Route.device_id == device.id, Route.is_active == True).all()
        for r in routes:
            if r.protocol == "static" and r.next_hop:
                lines.append(f"ip route {r.destination_network} {r.netmask} {r.next_hop}")

        lines.extend([
            "!",
            "line vty 0 4",
            " transport input ssh",
            "!",
            "end",
        ])
        return "\n".join(lines)

    @staticmethod
    def _collect_config_content(
        db: Session, device: Device, environment: str
    ) -> tuple[str, str]:
        """
        Collect configuration content strictly respecting environment isolation.
        Returns (raw_content, collection_method).
        """
        env = environment.strip().upper()
        if env not in VALID_ENVIRONMENTS:
            raise EnvironmentIsolationError(f"Unsupported source environment '{environment}'.")

        if env == "SIMULATION":
            if (device.environment or "SIMULATION").upper() not in {"SIMULATION", "LAB"}:
                raise EnvironmentIsolationError(
                    f"Device '{device.hostname}' belongs to '{device.environment}', cannot collect as SIMULATION."
                )
            return ConfigManagementService.generate_simulated_config(db, device), "SIMULATION"

        # LAB or PRODUCTION: never fabricate real hardware config
        if env == "PRODUCTION" and not getattr(settings, "PRODUCTION_EXECUTION_ENABLED", False):
            raise EnvironmentIsolationError(
                "PRODUCTION configuration collection is disabled by default."
            )

        profile = (
            db.query(DeviceConnectionProfile)
            .filter(
                DeviceConnectionProfile.device_id == device.id,
                DeviceConnectionProfile.environment == env,
                DeviceConnectionProfile.is_approved == True,
            )
            .first()
        )
        if not profile:
            raise EnvironmentIsolationError(
                f"No approved {env} connection profile configured for device '{device.hostname}'."
            )

        if profile.connection_status != "CONNECTED":
            raise ConfigManagementError(
                f"Device '{device.hostname}' {env} profile is '{profile.connection_status}'. "
                "Real-device config backup requires an active verified SSH session."
            )

        # Read-only collection via SSHConnector would run 'show running-config' if supported;
        # we never fabricate real device output.
        raise ConfigManagementError(
            f"Live SSH config retrieval for {env} device '{device.hostname}' is not available in offline mode."
        )

    @staticmethod
    def backup_device_config(
        db: Session,
        device_id: str,
        actor: str,
        environment: str = "SIMULATION",
        config_type: str = "running-config",
        mark_as_baseline: bool = False,
        override_content: Optional[str] = None,
    ) -> Dict[str, Any]:
        device = db.query(Device).filter(Device.id == device_id).first()
        if not device:
            raise ConfigManagementError(f"Device '{device_id}' not found.")

        env = (environment or "SIMULATION").strip().upper()
        if env not in VALID_ENVIRONMENTS:
            raise EnvironmentIsolationError(f"Invalid environment '{environment}'.")

        ctype = (config_type or "running-config").strip().lower()
        if ctype not in VALID_CONFIG_TYPES:
            raise ConfigManagementError(f"Invalid config_type '{config_type}'.")

        if override_content is not None:
            if env != "SIMULATION":
                raise EnvironmentIsolationError(
                    "Manual configuration content override is only permitted in SIMULATION."
                )
            raw_content = override_content
            method = "SIMULATION"
        else:
            raw_content, method = ConfigManagementService._collect_config_content(db, device, env)

        content_hash = compute_config_hash(raw_content)
        redacted = redact_sensitive_config(raw_content)

        latest = (
            db.query(ConfigSnapshot)
            .filter(
                ConfigSnapshot.device_id == device.id,
                ConfigSnapshot.source_environment == env,
                ConfigSnapshot.config_type == ctype,
            )
            .order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc())
            .first()
        )

        # Duplicate / unchanged config handling
        if latest and latest.content_hash == content_hash and not mark_as_baseline:
            return {
                "snapshot": latest,
                "unchanged": True,
                "version_number": latest.version_number or 1,
                "message": "Configuration unchanged since latest backup; existing version retained.",
            }

        next_version = (latest.version_number or 1) + 1 if latest else 1
        snap = ConfigSnapshot(
            device_id=device.id,
            config_type="baseline" if mark_as_baseline else ctype,
            version_number=next_version,
            previous_version_id=latest.id if latest else None,
            content=raw_content,
            redacted_content=redacted,
            content_hash=content_hash,
            source_environment=env,
            collection_method=method,
            collection_status="SUCCESS",
            created_by=actor,
            is_approved_baseline=mark_as_baseline,
        )
        db.add(snap)
        db.add(
            AuditLog(
                username=actor,
                action="CONFIG_BACKUP_CREATED",
                resource_type="CONFIG_SNAPSHOT",
                resource_id=device.id,
                details={
                    "device_id": device.id,
                    "hostname": device.hostname,
                    "version_number": next_version,
                    "source_environment": env,
                    "config_type": snap.config_type,
                    "content_hash": content_hash,
                    "is_approved_baseline": mark_as_baseline,
                },
                status="SUCCESS",
            )
        )
        db.commit()
        db.refresh(snap)

        return {
            "snapshot": snap,
            "unchanged": False,
            "version_number": next_version,
            "message": f"Created configuration backup v{next_version} ({env}).",
        }

    @staticmethod
    def get_device_versions(
        db: Session, device_id: str, environment: Optional[str] = None
    ) -> List[ConfigSnapshot]:
        q = db.query(ConfigSnapshot).filter(ConfigSnapshot.device_id == device_id)
        if environment:
            q = q.filter(ConfigSnapshot.source_environment == environment.strip().upper())
        return q.order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc()).all()

    @staticmethod
    def serialize_snapshot(snap: ConfigSnapshot, include_content: bool = False) -> Dict[str, Any]:
        safe_content = snap.redacted_content or redact_sensitive_config(snap.content)
        data = {
            "id": snap.id,
            "device_id": snap.device_id,
            "config_type": snap.config_type,
            "version_number": snap.version_number or 1,
            "previous_version_id": snap.previous_version_id,
            "content_hash": snap.content_hash,
            "source_environment": snap.source_environment or "SIMULATION",
            "collection_method": snap.collection_method or "SIMULATION",
            "collection_status": snap.collection_status or "SUCCESS",
            "created_by": snap.created_by or "system",
            "is_approved_baseline": bool(snap.is_approved_baseline),
            "created_at": snap.created_at.isoformat() if snap.created_at else None,
        }
        if include_content:
            data["content"] = safe_content
        return data

    @staticmethod
    def compare_versions(
        db: Session, snapshot_a_id: str, snapshot_b_id: str
    ) -> Dict[str, Any]:
        snap_a = db.query(ConfigSnapshot).filter(ConfigSnapshot.id == snapshot_a_id).first()
        snap_b = db.query(ConfigSnapshot).filter(ConfigSnapshot.id == snapshot_b_id).first()
        if not snap_a or not snap_b:
            raise ConfigManagementError("One or both configuration snapshots were not found.")
        if (snap_a.source_environment or "SIMULATION") != (snap_b.source_environment or "SIMULATION"):
            raise EnvironmentIsolationError(
                "Cannot compare snapshots across different source environments."
            )

        text_a = snap_a.redacted_content or redact_sensitive_config(snap_a.content)
        text_b = snap_b.redacted_content or redact_sensitive_config(snap_b.content)

        lines_a = [ln.strip() for ln in text_a.splitlines() if ln.strip() and not ln.strip().startswith("!")]
        lines_b = [ln.strip() for ln in text_b.splitlines() if ln.strip() and not ln.strip().startswith("!")]

        diff = list(difflib.Differ().compare(lines_a, lines_b))
        added = [ln[2:] for ln in diff if ln.startswith("+ ")]
        removed = [ln[2:] for ln in diff if ln.startswith("- ")]
        modified_sections: List[str] = []
        current_section: Optional[str] = None
        for ln in diff:
            body = ln[2:].strip()
            if body.startswith("interface ") or body.startswith("router ") or body.startswith("vlan ") or body.startswith("ip access-list"):
                current_section = body
            if (ln.startswith("+ ") or ln.startswith("- ")) and current_section and current_section not in modified_sections:
                modified_sections.append(current_section)
        unchanged = snap_a.content_hash == snap_b.content_hash or (len(added) == 0 and len(removed) == 0)

        unified = "\n".join(
            difflib.unified_diff(
                lines_a,
                lines_b,
                fromfile=f"v{snap_a.version_number or 1} ({snap_a.id[:8]})",
                tofile=f"v{snap_b.version_number or 1} ({snap_b.id[:8]})",
                lineterm="",
            )
        )

        return {
            "snapshot_a_id": snap_a.id,
            "snapshot_b_id": snap_b.id,
            "device_id": snap_a.device_id,
            "source_environment": snap_a.source_environment or "SIMULATION",
            "unchanged": unchanged,
            "added_lines": added,
            "removed_lines": removed,
            "modified_sections": modified_sections,
            "total_differences": len(added) + len(removed),
            "unified_diff": unified,
        }

    @staticmethod
    def prepare_restore_preview(
        db: Session, device_id: str, target_snapshot_id: str, actor: str
    ) -> Dict[str, Any]:
        device = db.query(Device).filter(Device.id == device_id).first()
        if not device:
            raise ConfigManagementError(f"Device '{device_id}' not found.")

        target = (
            db.query(ConfigSnapshot)
            .filter(ConfigSnapshot.id == target_snapshot_id, ConfigSnapshot.device_id == device_id)
            .first()
        )
        if not target:
            raise ConfigManagementError("Target backup snapshot not found for this device.")

        current_snap = (
            db.query(ConfigSnapshot)
            .filter(
                ConfigSnapshot.device_id == device_id,
                ConfigSnapshot.source_environment == (target.source_environment or "SIMULATION"),
            )
            .order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc())
            .first()
        )

        if current_snap:
            current_text = current_snap.redacted_content or redact_sensitive_config(current_snap.content)
        else:
            current_text = redact_sensitive_config(
                ConfigManagementService.generate_simulated_config(db, device)
            )
        target_text = target.redacted_content or redact_sensitive_config(target.content)

        lines_curr = [ln.rstrip() for ln in current_text.splitlines() if ln.strip() and not ln.strip().startswith("!")]
        lines_targ = [ln.rstrip() for ln in target_text.splitlines() if ln.strip() and not ln.strip().startswith("!")]
        diff = list(difflib.Differ().compare(lines_curr, lines_targ))
        added = [ln[2:] for ln in diff if ln.startswith("+ ")]
        removed = [ln[2:] for ln in diff if ln.startswith("- ")]

        impact = BlastRadiusEngine.calculate_blast_radius(db, "device", device.id)

        db.add(
            AuditLog(
                username=actor,
                action="CONFIG_RESTORE_PREVIEW_GENERATED",
                resource_type="CONFIG_SNAPSHOT",
                resource_id=target.id,
                details={
                    "device_id": device.id,
                    "target_snapshot_id": target.id,
                    "target_version": target.version_number,
                    "source_environment": target.source_environment,
                    "differences": len(added) + len(removed),
                },
                status="SUCCESS",
            )
        )
        db.commit()

        return {
            "device_id": device.id,
            "hostname": device.hostname,
            "target_snapshot_id": target.id,
            "target_version": target.version_number or 1,
            "source_environment": target.source_environment or "SIMULATION",
            "requires_approval": True,
            "recommended_operation": "RESTORE_CONFIG_SNAPSHOT",
            "added_lines": added,
            "removed_lines": removed,
            "modified_sections": _extract_sections(added + removed),
            "current_config_preview": current_text,
            "target_config_preview": target_text,
            "impact_assessment": impact,
        }
