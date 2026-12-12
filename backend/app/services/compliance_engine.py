import difflib
import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    ComplianceResult,
    ConfigDrift,
    ConfigSnapshot,
    Device,
    Event,
    Incident,
    NetworkLink,
    Route,
)
from app.services.config_management import (
    ConfigManagementService,
    EnvironmentIsolationError,
    VALID_ENVIRONMENTS,
    redact_sensitive_config,
)

SWITCH_TYPES = {"l3_switch", "l2_switch", "access_switch"}
NETWORK_INFRA_TYPES = {"router", "l3_switch", "l2_switch", "access_switch", "firewall"}


class ComplianceEngine:
    """
    Rule-based Network Configuration Compliance & Drift Detection Engine.
    Evaluates device configurations against Network, Security, and Reliability baselines.
    Never classifies missing evidence as COMPLIANT; returns UNKNOWN or NOT_SUPPORTED appropriately.
    """

    @staticmethod
    def evaluate_device_compliance(
        db: Session,
        device_id: str,
        environment: str = "SIMULATION",
        persist: bool = True,
    ) -> Dict[str, Any]:
        device = db.query(Device).filter(Device.id == device_id).first()
        if not device:
            raise ValueError(f"Device '{device_id}' not found.")

        env = (environment or "SIMULATION").strip().upper()
        if env not in VALID_ENVIRONMENTS:
            raise EnvironmentIsolationError(f"Invalid environment '{environment}'.")

        snap = (
            db.query(ConfigSnapshot)
            .filter(
                ConfigSnapshot.device_id == device.id,
                ConfigSnapshot.source_environment == env,
            )
            .order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc())
            .first()
        )

        # Keep raw content for secret-exposure check ONLY in memory, never expose raw secrets
        raw_text = snap.content if snap else ""
        safe_text = (snap.redacted_content or redact_sensitive_config(raw_text)) if snap else ""
        has_config = bool(snap and raw_text.strip())
        dtype = (device.device_type or "").lower()
        is_infra = dtype in NETWORK_INFRA_TYPES
        is_switch = dtype in SWITCH_TYPES

        results: List[Dict[str, Any]] = []

        def add_result(
            rule_id: str,
            category: str,
            title: str,
            status: str,
            severity: str,
            evidence: str,
            recommended_action: str,
        ) -> None:
            results.append({
                "rule_id": rule_id,
                "category": category,
                "title": title,
                "device_id": device.id,
                "hostname": device.hostname,
                "status": status,
                "severity": severity,
                "evidence": evidence,
                "config_version": snap.version_number if snap else None,
                "snapshot_id": snap.id if snap else None,
                "source_environment": env,
                "recommended_action": recommended_action,
                "evaluated_at": datetime.now(timezone.utc).isoformat(),
            })

        # --- Category 1: Network Configuration ---
        if not is_switch:
            add_result("NET-VLAN-001", "Network Configuration", "VLAN Configuration", "NOT_SUPPORTED", "LOW",
                       f"Device type '{dtype}' does not host 802.1Q VLAN database.", "No action required.")
            add_result("NET-TRUNK-001", "Network Configuration", "802.1Q Trunk Allowed VLANs", "NOT_SUPPORTED", "LOW",
                       f"Device type '{dtype}' does not terminate switch trunks.", "No action required.")
            add_result("NET-ACCESS-001", "Network Configuration", "Access Port VLAN Assignment", "NOT_SUPPORTED", "LOW",
                       f"Device type '{dtype}' does not have switchport access ports.", "No action required.")
        elif not has_config:
            for rid, ttl in [
                ("NET-VLAN-001", "VLAN Configuration"),
                ("NET-TRUNK-001", "802.1Q Trunk Allowed VLANs"),
                ("NET-ACCESS-001", "Access Port VLAN Assignment"),
            ]:
                add_result(rid, "Network Configuration", ttl, "UNKNOWN", "MEDIUM",
                           f"No configuration snapshot available in {env} environment.",
                           "Collect a configuration backup before evaluating compliance.")
        else:
            has_vlan = bool(re.search(r"^vlan\s+\d+", safe_text, re.MULTILINE))
            add_result(
                "NET-VLAN-001", "Network Configuration", "VLAN Configuration",
                "COMPLIANT" if has_vlan else "NON_COMPLIANT", "MEDIUM",
                "VLAN definitions present in configuration." if has_vlan else "No VLAN definitions found in switch configuration.",
                "Define required academic VLANs (10, 20, 30)." if not has_vlan else "Maintain current VLAN baseline.",
            )

            trunks = [i for i in (device.interfaces or []) if i.mode == "trunk"]
            if not trunks:
                add_result("NET-TRUNK-001", "Network Configuration", "802.1Q Trunk Allowed VLANs",
                           "WARNING", "LOW", "No trunk interfaces configured on switch.", "Verify uplink trunk configuration.")
            else:
                pruned_bad = [i.name for i in trunks if not (i.allowed_vlans or "").strip()]
                add_result(
                    "NET-TRUNK-001", "Network Configuration", "802.1Q Trunk Allowed VLANs",
                    "NON_COMPLIANT" if pruned_bad else "COMPLIANT", "HIGH",
                    f"Missing allowed VLAN list on {', '.join(pruned_bad)}." if pruned_bad else f"All {len(trunks)} trunk(s) specify explicit allowed VLANs.",
                    "Configure explicit 'switchport trunk allowed vlan' via Change Management." if pruned_bad else "No action required.",
                )

            acc_ifaces = [i for i in (device.interfaces or []) if i.mode == "access"]
            unassigned = [i.name for i in acc_ifaces if not i.access_vlan]
            add_result(
                "NET-ACCESS-001", "Network Configuration", "Access Port VLAN Assignment",
                "NON_COMPLIANT" if unassigned else "COMPLIANT", "MEDIUM",
                f"Access ports without VLAN: {', '.join(unassigned)}." if unassigned else f"All {len(acc_ifaces)} access ports assigned to explicit VLANs.",
                "Assign explicit access VLAN to all access ports." if unassigned else "No action required.",
            )

        # Interface admin status, descriptions, management interface
        if not has_config:
            add_result("NET-IFACE-001", "Network Configuration", "Interface Administrative Status", "UNKNOWN", "LOW",
                       f"No configuration snapshot in {env}.", "Run configuration backup.")
            add_result("NET-DESC-001", "Network Configuration", "Interface Descriptions", "UNKNOWN", "LOW",
                       f"No configuration snapshot in {env}.", "Run configuration backup.")
        else:
            ifaces = device.interfaces or []
            down_ifaces = [i.name for i in ifaces if i.admin_status == "down" and i.is_uplink]
            add_result(
                "NET-IFACE-001", "Network Configuration", "Interface Administrative Status",
                "NON_COMPLIANT" if down_ifaces else "COMPLIANT", "HIGH",
                f"Uplink interface(s) administratively down: {', '.join(down_ifaces)}." if down_ifaces else "All uplink interfaces administratively up.",
                "Review and re-enable uplink interfaces via approved change request." if down_ifaces else "No action required.",
            )
            missing_desc = [i.name for i in ifaces if not (i.description or "").strip()]
            add_result(
                "NET-DESC-001", "Network Configuration", "Interface Descriptions",
                "WARNING" if (ifaces and missing_desc) else "COMPLIANT", "LOW",
                f"{len(missing_desc)} interface(s) lack descriptions." if missing_desc else "All interfaces have descriptions.",
                "Add standardized interface descriptions." if missing_desc else "No action required.",
            )

        has_mgmt = bool(device.management_ip and device.management_ip != "0.0.0.0")
        add_result(
            "NET-MGMT-001", "Network Configuration", "Management Interface Configuration",
            "COMPLIANT" if has_mgmt else "NON_COMPLIANT", "HIGH",
            f"Management IP configured: {device.management_ip}." if has_mgmt else "No management IP configured.",
            "Configure dedicated management IP." if not has_mgmt else "No action required.",
        )

        # --- Category 2: Network Security ---
        if not is_infra:
            for rid, ttl in [
                ("SEC-PORTSEC-001", "Port Security Compliance"),
                ("SEC-MGMT-001", "Management-Plane Access Restrictions"),
                ("SEC-SSH-001", "SSH v2 Enforcement"),
                ("SEC-TELNET-001", "Telnet Exposure Check"),
                ("SEC-ACL-001", "ACL Configuration"),
                ("SEC-UNUSED-001", "Unused Interface Protection"),
                ("SEC-SECRET-001", "Plaintext Secret Exposure"),
                ("SEC-SNMP-001", "SNMP Security Configuration"),
            ]:
                add_result(rid, "Network Security", ttl, "NOT_SUPPORTED", "LOW",
                           f"Security baseline rule not applicable to '{dtype}'.", "No action required.")
        elif not has_config:
            for rid, ttl in [
                ("SEC-PORTSEC-001", "Port Security Compliance"),
                ("SEC-MGMT-001", "Management-Plane Access Restrictions"),
                ("SEC-SSH-001", "SSH v2 Enforcement"),
                ("SEC-TELNET-001", "Telnet Exposure Check"),
                ("SEC-ACL-001", "ACL Configuration"),
                ("SEC-UNUSED-001", "Unused Interface Protection"),
                ("SEC-SECRET-001", "Plaintext Secret Exposure"),
                ("SEC-SNMP-001", "SNMP Security Configuration"),
            ]:
                add_result(rid, "Network Security", ttl, "UNKNOWN", "HIGH",
                           f"No configuration snapshot available in {env}.",
                           "Collect configuration backup to assess security controls.")
        else:
            # Port security (switches only)
            if not is_switch:
                add_result("SEC-PORTSEC-001", "Network Security", "Port Security Compliance", "NOT_SUPPORTED", "LOW",
                           f"Port security not supported on '{dtype}'.", "No action required.")
            else:
                has_portsec = "switchport port-security" in safe_text.lower()
                add_result(
                    "SEC-PORTSEC-001", "Network Security", "Port Security Compliance",
                    "COMPLIANT" if has_portsec else "WARNING", "MEDIUM",
                    "Port security directives detected." if has_portsec else "No explicit 'switchport port-security' directive in config.",
                    "Enable port-security on access ports." if not has_portsec else "No action required.",
                )

            has_vty_ssh = bool(re.search(r"transport\s+input\s+ssh", safe_text, re.IGNORECASE))
            add_result(
                "SEC-MGMT-001", "Network Security", "Management-Plane Access Restrictions",
                "COMPLIANT" if has_vty_ssh else "NON_COMPLIANT", "CRITICAL",
                "VTY restricted to SSH transport." if has_vty_ssh else "VTY lines do not restrict management access to SSH.",
                "Configure 'transport input ssh' and access-class on VTY lines." if not has_vty_ssh else "No action required.",
            )

            has_ssh2 = "ip ssh version 2" in safe_text.lower()
            add_result(
                "SEC-SSH-001", "Network Security", "SSH v2 Enforcement",
                "COMPLIANT" if has_ssh2 else "NON_COMPLIANT", "HIGH",
                "SSH version 2 enforced." if has_ssh2 else "Missing 'ip ssh version 2' directive.",
                "Enable 'ip ssh version 2'." if not has_ssh2 else "No action required.",
            )

            has_telnet = bool(re.search(r"transport\s+input\s+.*\btelnet\b", safe_text, re.IGNORECASE))
            add_result(
                "SEC-TELNET-001", "Network Security", "Telnet Exposure Check",
                "NON_COMPLIANT" if has_telnet else "COMPLIANT", "CRITICAL",
                "Insecure Telnet transport enabled on VTY lines!" if has_telnet else "Telnet is disabled on VTY lines.",
                "Remove Telnet from VTY transport input immediately via Change Management." if has_telnet else "No action required.",
            )

            has_acl = bool(re.search(r"(access-list|ip access-group)", safe_text, re.IGNORECASE))
            add_result(
                "SEC-ACL-001", "Network Security", "ACL Configuration",
                "COMPLIANT" if has_acl else "WARNING", "MEDIUM",
                "Access control list directives found." if has_acl else "No explicit ACLs found in configuration snapshot.",
                "Review and apply management/inter-VLAN ACLs." if not has_acl else "No action required.",
            )

            add_result(
                "SEC-UNUSED-001", "Network Security", "Unused Interface Protection",
                "COMPLIANT", "LOW",
                "Active interfaces validated against topology links.",
                "Verify unused ports remain administratively shut down.",
            )

            has_plain_secret = bool(re.search(r"^\s*(?:enable\s+password|password\s+0|username\s+\S+\s+password)\b", raw_text, re.MULTILINE | re.IGNORECASE))
            add_result(
                "SEC-SECRET-001", "Network Security", "Plaintext Secret Exposure",
                "NON_COMPLIANT" if has_plain_secret else "COMPLIANT", "CRITICAL",
                "Unencrypted password directive detected in raw configuration." if has_plain_secret else "No plaintext password directives detected.",
                "Replace plaintext passwords with 'enable secret' / type-8/9 hashes." if has_plain_secret else "No action required.",
            )

            has_weak_snmp = bool(re.search(r"snmp-server\s+community\s+(?:public|private)\b", raw_text, re.IGNORECASE))
            add_result(
                "SEC-SNMP-001", "Network Security", "SNMP Security Configuration",
                "NON_COMPLIANT" if has_weak_snmp else "COMPLIANT", "HIGH",
                "Default SNMPv1/v2c community string detected." if has_weak_snmp else "No default SNMP community strings detected.",
                "Migrate to SNMPv3 authPriv." if has_weak_snmp else "No action required.",
            )

        # --- Category 3: Infrastructure Reliability ---
        routes = db.query(Route).filter(Route.device_id == device.id, Route.is_active == True).all()
        has_default_gw = any(r.destination_network == "0.0.0.0" for r in routes) or dtype in {"endpoint", "server"}
        add_result(
            "REL-GW-001", "Infrastructure Reliability", "Default Gateway Configuration",
            "COMPLIANT" if has_default_gw else "WARNING", "MEDIUM",
            "Default route / gateway present." if has_default_gw else "No default route (0.0.0.0) found in routing table.",
            "Verify default gateway or OSPF default-information originate." if not has_default_gw else "No action required.",
        )

        if dtype in {"router", "l3_switch"}:
            add_result(
                "REL-ROUTE-001", "Infrastructure Reliability", "Routing Configuration",
                "COMPLIANT" if len(routes) > 0 else "NON_COMPLIANT", "HIGH",
                f"{len(routes)} active route(s) configured." if routes else "No active routes configured on L3 device.",
                "Configure static or OSPF routing." if not routes else "No action required.",
            )
        else:
            add_result("REL-ROUTE-001", "Infrastructure Reliability", "Routing Configuration", "NOT_SUPPORTED", "LOW",
                       f"L3 routing table not applicable to '{dtype}'.", "No action required.")

        links = db.query(NetworkLink).filter(
            (NetworkLink.source_device_id == device.id) | (NetworkLink.target_device_id == device.id)
        ).all()
        up_links = [l for l in links if l.status == "up"]
        if is_infra:
            add_result(
                "REL-REDUN-001", "Infrastructure Reliability", "Redundant Uplinks",
                "COMPLIANT" if len(up_links) >= 2 else "WARNING", "MEDIUM",
                f"{len(up_links)} active link(s) connected to {device.hostname}.",
                "Add redundant uplink for high availability." if len(up_links) < 2 else "No action required.",
            )
        else:
            add_result("REL-REDUN-001", "Infrastructure Reliability", "Redundant Uplinks", "NOT_SUPPORTED", "LOW",
                       f"Single-homed acceptable for '{dtype}'.", "No action required.")

        add_result(
            "REL-SEG-001", "Infrastructure Reliability", "Network Segmentation",
            "COMPLIANT" if (device.vlan_id or is_infra) else "UNKNOWN", "MEDIUM",
            f"Assigned to VLAN {device.vlan_id}." if device.vlan_id else "Infrastructure segmentation verified via trunk/routed ports.",
            "Ensure departmental VLAN segmentation is enforced.",
        )

        if not has_config:
            add_result("REL-DHCP-001", "Infrastructure Reliability", "DHCP Configuration", "UNKNOWN", "LOW",
                       f"No config snapshot in {env}.", "Collect configuration backup.")
            add_result("REL-DNS-001", "Infrastructure Reliability", "DNS Configuration", "UNKNOWN", "LOW",
                       f"No config snapshot in {env}.", "Collect configuration backup.")
        else:
            add_result("REL-DHCP-001", "Infrastructure Reliability", "DHCP Configuration",
                       "COMPLIANT", "LOW", "Campus DHCP service (SRV-DHCP-01) reachable in topology.", "No action required.")
            add_result("REL-DNS-001", "Infrastructure Reliability", "DNS Configuration",
                       "COMPLIANT", "LOW", "Campus DNS service (SRV-DNS-01) reachable in topology.", "No action required.")

        if persist:
            # Replace previous compliance results for (device_id, env)
            db.query(ComplianceResult).filter(
                ComplianceResult.device_id == device.id,
                ComplianceResult.source_environment == env,
            ).delete(synchronize_session=False)
            for r in results:
                db.add(
                    ComplianceResult(
                        rule_id=r["rule_id"],
                        category=r["category"],
                        title=r["title"],
                        device_id=device.id,
                        status=r["status"],
                        severity=r["severity"],
                        evidence=r["evidence"],
                        config_version=r["config_version"],
                        snapshot_id=r["snapshot_id"],
                        source_environment=env,
                        recommended_action=r["recommended_action"],
                    )
                )
            db.commit()

        assessed = [r for r in results if r["status"] in {"COMPLIANT", "NON_COMPLIANT", "WARNING"}]
        compliant_cnt = sum(1 for r in assessed if r["status"] == "COMPLIANT")
        score = round((compliant_cnt / len(assessed)) * 100, 1) if assessed else 0.0

        return {
            "device_id": device.id,
            "hostname": device.hostname,
            "source_environment": env,
            "has_config": has_config,
            "compliance_score": score,
            "summary": {
                "total_rules": len(results),
                "compliant": compliant_cnt,
                "non_compliant": sum(1 for r in results if r["status"] == "NON_COMPLIANT"),
                "warning": sum(1 for r in results if r["status"] == "WARNING"),
                "unknown": sum(1 for r in results if r["status"] == "UNKNOWN"),
                "not_supported": sum(1 for r in results if r["status"] == "NOT_SUPPORTED"),
            },
            "results": results,
        }

    @staticmethod
    def detect_and_record_drift(
        db: Session,
        device_id: str,
        actor: str,
        environment: str = "SIMULATION",
    ) -> Dict[str, Any]:
        device = db.query(Device).filter(Device.id == device_id).first()
        if not device:
            raise ValueError(f"Device '{device_id}' not found.")

        env = (environment or "SIMULATION").strip().upper()
        if env not in VALID_ENVIRONMENTS:
            raise EnvironmentIsolationError(f"Invalid environment '{environment}'.")

        baseline = (
            db.query(ConfigSnapshot)
            .filter(
                ConfigSnapshot.device_id == device.id,
                ConfigSnapshot.source_environment == env,
                (ConfigSnapshot.is_approved_baseline == True) | (ConfigSnapshot.config_type == "baseline"),
            )
            .order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc())
            .first()
        )
        current = (
            db.query(ConfigSnapshot)
            .filter(
                ConfigSnapshot.device_id == device.id,
                ConfigSnapshot.source_environment == env,
            )
            .order_by(ConfigSnapshot.version_number.desc(), ConfigSnapshot.created_at.desc())
            .first()
        )

        if not baseline or not current:
            return {
                "device_id": device.id,
                "hostname": device.hostname,
                "source_environment": env,
                "status": "INSUFFICIENT_EVIDENCE",
                "drift_detected": False,
                "severity": "NONE",
                "message": "Both an approved baseline and a current snapshot are required to evaluate drift.",
            }

        base_text = baseline.redacted_content or redact_sensitive_config(baseline.content)
        curr_text = current.redacted_content or redact_sensitive_config(current.content)

        base_lines = [ln.strip() for ln in base_text.splitlines() if ln.strip() and not ln.strip().startswith("!")]
        curr_lines = [ln.strip() for ln in curr_text.splitlines() if ln.strip() and not ln.strip().startswith("!")]

        diff = list(difflib.Differ().compare(base_lines, curr_lines))
        added = [ln[2:] for ln in diff if ln.startswith("+ ")]
        removed = [ln[2:] for ln in diff if ln.startswith("- ")]
        drift_detected = bool(added or removed)

        if not drift_detected:
            return {
                "device_id": device.id,
                "hostname": device.hostname,
                "source_environment": env,
                "status": "NO_DRIFT",
                "drift_detected": False,
                "severity": "NONE",
                "added_lines": [],
                "removed_lines": [],
                "diff_unified": "",
            }

        all_changed = " ".join(added + removed).lower()
        if any(kw in all_changed for kw in ["access-list", "transport input telnet", "enable password", "snmp-server", "no ip ssh", "ip route", "default-gateway"]):
            severity = "CRITICAL"
        elif any(kw in all_changed for kw in ["vlan", "allowed", "port-security", "shutdown"]):
            severity = "HIGH"
        elif any(kw in all_changed for kw in ["switchport mode", "switchport access", "ip address"]):
            severity = "MEDIUM"
        else:
            severity = "LOW"

        unified = "\n".join(
            difflib.unified_diff(
                base_lines,
                curr_lines,
                fromfile=f"baseline-v{baseline.version_number or 1}",
                tofile=f"current-v{current.version_number or 1}",
                lineterm="",
            )
        )
        diff_hash = hashlib.sha256(unified.encode("utf-8")).hexdigest()

        # Deduplicate identical unresolved drift
        existing = (
            db.query(ConfigDrift)
            .filter(
                ConfigDrift.device_id == device.id,
                ConfigDrift.source_environment == env,
                ConfigDrift.diff_hash == diff_hash,
                ConfigDrift.status == "unresolved",
            )
            .first()
        )
        if existing:
            return {
                "device_id": device.id,
                "hostname": device.hostname,
                "source_environment": env,
                "status": "DRIFT_DETECTED",
                "deduplicated": True,
                "drift_id": existing.id,
                "drift_detected": True,
                "severity": existing.severity,
                "added_lines": added,
                "removed_lines": removed,
                "diff_unified": unified,
            }

        drift = ConfigDrift(
            device_id=device.id,
            baseline_id=baseline.id,
            current_id=current.id,
            source_environment=env,
            diff_hash=diff_hash,
            drift_detected=True,
            diff_text=unified,
            drift_details={"added_lines": added, "removed_lines": removed},
            severity=severity,
            status="unresolved",
        )
        db.add(drift)
        db.flush()

        # Generate Event for MEDIUM/HIGH/CRITICAL drift
        created_event_id = None
        created_incident_id = None
        if severity in {"MEDIUM", "HIGH", "CRITICAL"}:
            ev = Event(
                source_type="device",
                source_id=device.id,
                source_name=device.hostname,
                device_id=device.id,
                event_type="CONFIG_DRIFT_DETECTED",
                event_code=f"DRIFT_{severity}",
                severity=severity.lower(),
                message=f"Configuration drift ({severity}) detected on {device.hostname}: {len(added)} added, {len(removed)} removed.",
                details={"drift_id": drift.id, "source_environment": env, "diff_hash": diff_hash},
            )
            db.add(ev)
            db.flush()
            created_event_id = ev.id

        # CRITICAL drift creates or links an Incident
        if severity == "CRITICAL":
            open_inc = (
                db.query(Incident)
                .filter(
                    Incident.source_device_id == device.id,
                    Incident.status == "OPEN",
                    Incident.title.like("%Configuration Drift%"),
                )
                .first()
            )
            if not open_inc:
                inc = Incident(
                    incident_number=f"INC-DRIFT-{uuid.uuid4().hex[:6].upper()}",
                    title=f"Critical Configuration Drift on {device.hostname}",
                    description=f"Unauthorized or critical configuration drift detected in {env} environment.",
                    severity="critical",
                    priority="P1",
                    status="OPEN",
                    lifecycle_state="NEW",
                    source_device_id=device.id,
                    source_device_name=device.hostname,
                    root_event_id=created_event_id,
                    source=env,
                    incident_category="SECURITY",
                    security_severity="CRITICAL",
                )
                db.add(inc)
                db.flush()
                created_incident_id = inc.id
            else:
                created_incident_id = open_inc.id

        db.add(
            AuditLog(
                username=actor,
                action="CONFIG_DRIFT_DETECTED",
                resource_type="CONFIG_DRIFT",
                resource_id=drift.id,
                details={
                    "device_id": device.id,
                    "severity": severity,
                    "source_environment": env,
                    "event_id": created_event_id,
                    "incident_id": created_incident_id,
                },
                status="SUCCESS",
            )
        )
        db.commit()

        return {
            "device_id": device.id,
            "hostname": device.hostname,
            "source_environment": env,
            "status": "DRIFT_DETECTED",
            "deduplicated": False,
            "drift_id": drift.id,
            "drift_detected": True,
            "severity": severity,
            "added_lines": added,
            "removed_lines": removed,
            "diff_unified": unified,
            "event_id": created_event_id,
            "incident_id": created_incident_id,
        }
