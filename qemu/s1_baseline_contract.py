"""Conservative, read-only adjudication of one frozen virtual S1 baseline.

A PASS is a machine-evidence candidate, never an independent approval or a
physical-camera claim. Manifest identity is SHA256 of canonical UTF-8 JSON
(sorted keys, compact separators, ensure_ascii=False); file-byte hashes remain
separate artifact identities. This module opens no guest control connection.
"""
import hashlib
import json
from pathlib import Path
import re

from s1_boot_evidence import StartupEvidence


PASS = 'PASS'
FAIL = 'FAIL_CONFIRMED'
UNKNOWN = 'INCONCLUSIVE'


def manifest_digest(manifest):
    return hashlib.sha256(json.dumps(manifest, sort_keys=True,
        separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def file_digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _sha(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _inside(root, name):
    if not isinstance(name, str) or not name or '\\' in name:
        return None
    relative = Path(name)
    if relative.is_absolute() or '..' in relative.parts:
        return None
    target = root / relative
    # Neither links nor path traversal may borrow a different case's artifacts.
    if any(part.is_symlink() for part in (target, *target.parents)):
        return None
    try:
        if not target.resolve().is_relative_to(root.resolve()) or not target.is_file():
            return None
    except OSError:
        return None
    return target


def _rpc_result(raw):
    """Replay the existing transaction ledger; claimed status alone is not proof."""
    ledger = StartupEvidence()
    try:
        rows = raw['transactions']
        by_id = {row['id']: row for row in rows}
        if len(by_id) != len(rows):
            raise ValueError('duplicate transaction')
        begun = set()
        for event in raw['events']:
            kind = event['kind']
            if kind == 'request':
                row = by_id[event['transaction']]
                if row['id'] in begun:
                    raise ValueError('repeated request')
                new_id = ledger.begin(packet=row['packet'],group=row['group'],
                    command=row['command'],context=row['context'])
                if new_id != row['id']:
                    raise ValueError('request identity/order mismatch')
                begun.add(row['id'])
            elif kind in ('response', 'unmatched_response'):
                packet, group, command, context = event['identity']
                matched = ledger.respond(packet=packet,group=group,command=command,
                    context=context,status=event['status'])
                if matched != (kind == 'response'):
                    raise ValueError('response matched claim is false')
                if matched and event.get('transaction') not in begun:
                    raise ValueError('response without request')
            elif kind != 'unrelated_request':
                raise ValueError('unknown ledger event')
        if len(begun) != len(rows):
            raise ValueError('transaction has no actual request event')
        result = ledger.outcome(endpoint_hit=raw['endpoint_hit'],guest_error=raw.get('guest_error'))
        # Pending may be represented by null or F11E, but never by a made-up zero.
        for observed, claimed in zip(ledger.transactions, rows):
            status = claimed.get('status')
            if status == StartupEvidence.PENDING:
                status = None
            if observed['status'] != status:
                raise ValueError('declared terminal status not in paired events')
        return result, None
    except (KeyError, TypeError, ValueError, IndexError):
        return None, 'rpc_pairing_or_schema_invalid'


def evaluate_case(record, manifest):
    """Return three-state, joint-gate verdict and evidence references.

    Inputs are evidence records, not authority to make a guest successful.
    Unexpected/missing observations are INCONCLUSIVE; only a trusted original
    guest error or paired known failure can yield FAIL_CONFIRMED.
    """
    reasons = []
    stages = {}
    evidence = []

    def gate(name, ok, code):
        stages[name] = PASS if ok else UNKNOWN
        if not ok and code not in reasons:
            reasons.append(code)
        return bool(ok)

    def result(verdict):
        return dict(schema_version=1,case_id=record.get('case_id'),verdict=verdict,
            reason_codes=list(reasons),stage_results=dict(stages),
            evidence_refs=list(dict.fromkeys(evidence)),review_status='pending',
            physical_flash_safety_verified=False,
            scope='only the frozen virtual configuration')

    if not isinstance(record, dict) or not isinstance(manifest, dict):
        return dict(verdict=UNKNOWN,reason_codes=['record_or_manifest_invalid'],
            stage_results={},evidence_refs=[],review_status='pending',
            physical_flash_safety_verified=False)
    try:
        case_id = record.get('case_id')
        root = Path(record.get('case_root', ''))
        config = manifest.get('configuration', {})
        identity = (record.get('schema_version') == 1
            and isinstance(case_id,str) and re.fullmatch(r'case-\d{3,}',case_id)
            and root.is_absolute() and root.name == case_id
            and record.get('manifest_sha256') == manifest_digest(manifest)
            and _sha(record.get('firmware_profile_sha256'))
            and record.get('firmware_profile_sha256') == manifest.get('firmware_profile_sha256')
            and record.get('configuration_sha256') == manifest.get('configuration_sha256')
            and re.fullmatch('[0-9a-f]{40}',record.get('git_commit','')) is not None)
        gate('identity',identity,'identity_mismatch_or_missing')
        hashes = record.get('artifact_hashes', {})
        valid = {}
        for name, expected in hashes.items():
            path = _inside(root,name)
            valid[name] = bool(path and _sha(expected) and file_digest(path)==expected)
        gate('artifact_integrity',bool(valid) and all(valid.values()),'artifact_missing_changed_or_unsafe')

        def ref(name):
            if valid.get(name) is True:
                evidence.append(name)
                return True
            return False

        storage = record.get('storage_chain', {})
        core_bound = bool(identity and storage.get('case_id')==case_id and ref(storage.get('evidence_ref')))
        rpc, rpc_error = _rpc_result(record.get('strict_rpc',{}))
        if rpc_error:
            reasons.append(rpc_error)
        # Preserve an observed original error even if later tools/snapshots fail.
        if core_bound and rpc is not None and rpc['outcome']=='observed_failure':
            gate('storage',False,'original_guest_failure_observed')
            if record.get('harness_errors'):
                reasons.append('additional_harness_error')
            return result(FAIL)
        storage_ok = (core_bound and rpc is not None and rpc['outcome']=='completed_success'
            and record.get('startup_endpoint') is True
            and all(storage.get(name) is True for name in ('init52_completed',
                'init52_completed_before_op29','nvme_open','geometry','block_read','dfs_dispatch_zero')))
        gate('storage',storage_ok,'storage_joint_gate_incomplete')
        ui = record.get('ui_state',{})
        ui_ok = (ui.get('scene')==0x1001 and ui.get('modal')==0
            and ui.get('exit_reason')==0 and ui.get('flag1e')=='00'
            and record.get('clock_valid')=='0100' and ref(ui.get('evidence_ref')))
        gate('ui',ui_ok,'hud_clock_or_native_state_missing')
        frames = record.get('frames',[])
        roles = {}
        captures = set()
        frame_ok = True
        for frame in frames:
            path = frame.get('path')
            role = frame.get('role')
            capture = frame.get('capture_id','')
            image_path = _inside(root,path)
            is_png = False
            if image_path:
                with image_path.open('rb') as stream:
                    is_png = stream.read(8)==b'\x89PNG\r\n\x1a\n'
            visual = frame.get('visual_review',{})
            fresh = (frame.get('case_id')==case_id
                and isinstance(capture,str) and capture.startswith(case_id+'-')
                and capture not in captures and role not in roles
                and type(frame.get('swap')) is int and type(frame.get('swap_before')) is int
                and frame['swap']>frame['swap_before']
                and type(frame.get('draw_calls')) is int and frame['draw_calls']>0
                and type(frame.get('scan_tick')) is int
                and frame.get('sha256')==hashes.get(path)
                and ref(path) and is_png and visual.get('status')=='pass'
                and bool(visual.get('method'))
                and (role not in ('hud','returned') or visual.get('hud_controls') is True))
            frame_ok = frame_ok and fresh
            captures.add(capture)
            roles[role]=frame
        frame_ok = (frame_ok and all(role in roles for role in ('hud','changed','returned')))
        if frame_ok:
            ordered=[roles[role] for role in ('hud','changed','returned')]
            frame_ok = (ordered[0]['swap']<ordered[1]['swap']<ordered[2]['swap']
                and ordered[0]['scan_tick']<ordered[1]['scan_tick']<ordered[2]['scan_tick']
                and ordered[0]['sha256']!=ordered[1]['sha256']
                and ordered[1]['sha256']!=ordered[2]['sha256'])
        gate('frames',frame_ok,'fresh_native_frames_or_visual_review_missing')
        interaction = record.get('interaction',{})
        interaction_ok = (interaction.get('case_id')==case_id
            and all(interaction.get(name) is True for name in ('accepted','consumed','returned'))
            and interaction.get('input_path')==config.get('profile')
            and interaction.get('frame_roles')==['hud','changed','returned']
            and interaction.get('returned_scene')==0x1001 and interaction.get('returned_modal')==0
            and (interaction.get('changed_scene'),interaction.get('changed_modal'))!=(0x1001,0)
            and ref(interaction.get('evidence_ref')))
        if 'cli-assisted' in str(config.get('profile','')):
            restore = interaction.get('cli_restore',{})
            interaction_ok = interaction_ok and all(restore.get(name) is True for name in (
                'integer','vfp','temporary_stack','press_consumed','release_consumed'))
        gate('interaction',interaction_ok and frame_ok,'visible_input_return_or_context_restore_missing')
        ticks = record.get('stable_scan_ticks',[])
        needed = config.get('budgets',{}).get('stable_distinct_scan_ticks',128)
        stable = (type(needed) is int and needed>=128 and isinstance(ticks,list)
            and all(type(tick) is int and 0<=tick<=0xffffffff for tick in ticks)
            and len(set(ticks))>=needed)
        gate('stability',stable,'stable_scan_window_incomplete')
        budgets = record.get('observer_budget',[])
        bounded = bool(budgets) and all(type(row.get('limit')) is int
            and 1<=row['limit']<=12
            and type(row.get('samples')) is int and type(row.get('invalid_samples')) is int
            and 0<=row['invalid_samples']<=row['samples']<=row['limit']
            for row in budgets)
        gate('observer_budget',bounded,'observer_budget_invalid_or_exceeded')
        gate('errors',not record.get('errors') and not record.get('harness_errors'),'guest_or_harness_error_unresolved')
        exit_record = record.get('owner_exit',{})
        gate('owner_exit',all(exit_record.get(name) is True for name in (
            'snapshot_ok','log_prefix_verified','quit_accepted','processes_gone'))
            and ref(exit_record.get('evidence_ref')),'owner_lifecycle_incomplete')
        media = record.get('media',{})
        media_ok = (record.get('cold_boot') is True and record.get('first_attempt') is True
            and media.get('case_id')==case_id and media.get('fresh') is True
            and media.get('source_seed_sha256')==manifest.get('seed',{}).get('sha256')
            and media.get('before_sha256')==manifest.get('seed',{}).get('sha256')
            and media.get('after_sha256')==hashes.get(media.get('path'))
            and ref(media.get('path')))
        gate('media',media_ok,'fresh_cold_media_not_proven')
        return result(PASS if all(value==PASS for value in stages.values()) else UNKNOWN)
    except (KeyError,TypeError,ValueError,OSError,AttributeError):
        reasons.append('malformed_or_unreadable_evidence')
        return result(UNKNOWN)


def evaluate_series(records, manifest):
    """Admit exactly all ten first attempts, preserving order and every failure."""
    reasons = []
    expected_count = manifest.get('configuration',{}).get('series_length',10)
    if expected_count != 10 or len(records)!=10:
        reasons.append('series_requires_exactly_ten_attempts')
    if manifest.get('series_frozen') is not True:
        reasons.append('manifest_not_series_frozen')
    ids = [row.get('case_id') for row in records]
    roots = [row.get('case_root') for row in records]
    if len(set(ids))!=len(ids) or len(set(roots))!=len(roots):
        reasons.append('duplicate_case_or_medium')
    previous_end = None
    evaluated = []
    for index, row in enumerate(records,1):
        if row.get('case_id')!=f'case-{index:03d}' or row.get('case_index')!=index:
            reasons.append('series_sequence_gap_or_reorder')
        start,end = row.get('started_at'),row.get('ended_at')
        if (type(start) not in (int,float) or type(end) not in (int,float)
            or end<=start or (previous_end is not None and start<previous_end)):
            reasons.append('series_time_order_invalid')
        else:
            previous_end=end
        evaluated.append(evaluate_case(row,manifest))
    if any(row['verdict']!=PASS for row in evaluated):
        reasons.append('series_contains_nonpass_attempt')
    verdict = PASS if not reasons else (FAIL if any(row['verdict']==FAIL for row in evaluated) else UNKNOWN)
    return dict(schema_version=1,verdict=verdict,
        status='candidate_ready_for_review' if verdict==PASS else 'not_ready',
        reason_codes=list(dict.fromkeys(reasons)),total_attempts=len(records),
        cases=evaluated,review_status='pending',physical_flash_safety_verified=False)
