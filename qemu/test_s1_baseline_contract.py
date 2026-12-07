"""Behavioral negative controls for a *complete* stock QEMU baseline.

Every mutation below removes evidence whose absence must prevent admission.
Synthetic positive records are test data, never camera/VM acceptance evidence.
"""
import base64
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import tempfile
import unittest
import struct
import zlib

try:
    contract = importlib.import_module('s1_baseline_contract')
except ModuleNotFoundError as error:
    if error.name != 's1_baseline_contract':
        raise
    contract = None


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def png_pixel(red, green, blue):
    def chunk(kind, data):
        return struct.pack('>I', len(data))+kind+data+struct.pack('>I', zlib.crc32(kind+data))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))
        +chunk(b'IDAT',zlib.compress(bytes([0,red,green,blue])))+chunk(b'IEND',b''))


PNG = png_pixel(0,0,0)
CHANGED_PNG = png_pixel(255,255,255)


class BaselineContractTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(contract, 'complete baseline evaluator is not implemented')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.manifest = dict(schema_version=1, baseline_id='test-v1',
            firmware_profile_sha256='f'*64,
            configuration_sha256='c'*64,
            configuration=dict(profile='stock-cli-assisted-v1', series_length=10,
                budgets=dict(stable_distinct_scan_ticks=128, diagnostic_per_point=8)),
            seed=dict(sha256=hashlib.sha256(b'seed').hexdigest()),
            series_frozen=True)
        self.record = self.make_case(1)

    def make_case(self, number):
        case_id = f'case-{number:03d}'
        root = self.root/case_id
        root.mkdir()
        files = {'startup-evidence.json': b'{"raw":"synthetic test RPC"}',
                 'ui-evidence.json': b'{"raw":"synthetic test UI"}',
                 'interaction-evidence.json': b'{"raw":"synthetic test input"}',
                 'shutdown-evidence.json': b'{"raw":"synthetic test shutdown"}',
                 'nvme.raw': b'guest-written'}
        frames=[]
        for index, role in enumerate(('hud','changed','returned'), start=2):
            name=f'rendered/{role}.png'
            image=CHANGED_PNG if role=='changed' else PNG
            files[name]=image
            frames.append(dict(case_id=case_id, path=name,
                sha256=hashlib.sha256(image).hexdigest(), role=role,
                capture_id=f'{case_id}-swap-{index}', swap=index,
                swap_before=index-1, draw_calls=12, scan_tick=100+index,
                visual_review=dict(status='pass', method='synthetic-test-only',
                    hud_controls=(role!='changed'))))
        hashes={}
        for name, data in files.items():
            path=root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            hashes[name]=hashlib.sha256(data).hexdigest()
        rpc=dict(endpoint_hit=True,guest_error=None,
            transactions=[dict(id=1,packet=0x3a63c40,group=0x12000,
                command=0x29,context=[293,141],status=0)],
            events=[dict(kind='unmatched_response',identity=[0x3a63a10,0x12000,0x52,[293,141]],status=0,transaction=None),
                dict(kind='request',transaction=1),
                dict(kind='response',identity=[0x3a63c40,0x12000,0x29,[293,141]],status=0,transaction=1)])
        return dict(schema_version=1,case_id=case_id,case_index=number,
            case_root=str(root), manifest_sha256=digest(self.manifest),
            firmware_profile_sha256='f'*64,configuration_sha256='c'*64,
            git_commit='1'*40,cold_boot=True,first_attempt=True,
            started_at=number*1000,ended_at=number*1000+100,
            strict_rpc=rpc,startup_endpoint=True,
            storage_chain=dict(case_id=case_id,init52_completed=True,
                init52_completed_before_op29=True,nvme_open=True,geometry=True,
                block_read=True,dfs_dispatch_zero=True,evidence_ref='startup-evidence.json'),
            ui_state=dict(scene=0x1001,modal=0,exit_reason=0,flag1e='00',
                evidence_ref='ui-evidence.json'),clock_valid='0100',
            frames=frames,
            interaction=dict(case_id=case_id,accepted=True,consumed=True,
                returned=True,input_path='stock-cli-assisted-v1',
                cli_restore=dict(integer=True,vfp=True,temporary_stack=True,
                    press_consumed=True,release_consumed=True),
                frame_roles=['hud','changed','returned'],
                evidence_ref='interaction-evidence.json',
                changed_scene=0x70db,changed_modal=0,returned_scene=0x1001,returned_modal=0),
            stable_scan_ticks=list(range(200,328)),errors=[],harness_errors=[],
            observer_budget=[dict(name='point-a',limit=8,samples=4,invalid_samples=1,retired=True)],
            artifact_hashes=hashes,
            owner_exit=dict(snapshot_ok=True,log_prefix_verified=True,quit_accepted=True,
                processes_gone=True,evidence_ref='shutdown-evidence.json'),
            media=dict(case_id=case_id,path='nvme.raw',fresh=True,
                source_seed_sha256=self.manifest['seed']['sha256'],
                before_sha256=self.manifest['seed']['sha256'],
                after_sha256=hashes['nvme.raw']),review_status='pending')

    def verdict(self, record=None):
        result=contract.evaluate_case(self.record if record is None else record,self.manifest)
        self.assertIn('reason_codes',result)
        self.assertIn('stage_results',result)
        self.assertIn('evidence_refs',result)
        return result['verdict']

    def test_complete_positive_can_pass_without_claiming_final_approval(self):
        result=contract.evaluate_case(self.record,self.manifest)
        self.assertEqual(result['verdict'],'PASS')
        self.assertEqual(result['review_status'],'pending')
        self.assertFalse(result['physical_flash_safety_verified'])

    def test_timeout_is_inconclusive(self):
        self.record['harness_errors']=['host_deadline']
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_endpoint_without_rpc_is_inconclusive(self):
        self.record['strict_rpc']['transactions']=[]
        self.record['strict_rpc']['events']=[]
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_init52_zero_does_not_complete_op29(self):
        self.record['strict_rpc']['events']=self.record['strict_rpc']['events'][:1]
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_response_before_actual_request_cannot_pass(self):
        events=self.record['strict_rpc']['events']
        self.record['strict_rpc']['events']=[events[2],events[1]]
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_wrong_context_or_packet_cannot_pass(self):
        for position,value in ((0,0x3a63c44),(3,[293,142])):
            with self.subTest(position=position):
                record=deepcopy(self.record)
                record['strict_rpc']['events'][-1]['identity'][position]=value
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_f11e_is_pending(self):
        self.record['strict_rpc']['events'][-1]['status']=0xf11e
        self.record['strict_rpc']['transactions'][0]['status']=0xf11e
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_known_guest_error_preserved(self):
        self.record['strict_rpc']['guest_error']=0x31000002
        self.record['harness_errors']=['snapshot E14']
        self.assertEqual(self.verdict(),'FAIL_CONFIRMED')

    def test_guest_error_from_untrusted_case_cannot_confirm_failure(self):
        self.record['manifest_sha256']='0'*64
        self.record['strict_rpc']['guest_error']=0x31000002
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_matched_c201_is_confirmed_failure(self):
        self.record['strict_rpc']['transactions'][0]['status']=0xc201
        self.record['strict_rpc']['events'][-1]['status']=0xc201
        self.assertEqual(self.verdict(),'FAIL_CONFIRMED')

    def test_unclassified_status_not_guessed(self):
        self.record['strict_rpc']['transactions'][0]['status']=0xc202
        self.record['strict_rpc']['events'][-1]['status']=0xc202
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_old_frame_or_selector_only_cannot_pass(self):
        for mutate in ('old','selector'):
            with self.subTest(mutate=mutate):
                record=deepcopy(self.record)
                if mutate=='old':
                    record['frames'][0]['swap']=record['frames'][0]['swap_before']
                else:
                    record['frames']=[]
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_same_hud_hash_on_independent_cold_runs_is_allowed(self):
        second=self.make_case(2)
        self.assertEqual(second['frames'][0]['sha256'],self.record['frames'][0]['sha256'])
        self.assertEqual(self.verdict(second),'PASS')

    def test_cross_case_frame_or_capture_is_rejected(self):
        for field,value in (('case_id','case-999'),('capture_id','case-999-swap-2'),('path','../case-999/hud.png')):
            with self.subTest(field=field):
                record=deepcopy(self.record)
                record['frames'][0][field]=value
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_missing_or_changed_artifact_cannot_pass(self):
        (Path(self.record['case_root'])/'rendered/hud.png').write_bytes(b'old frame')
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_evidence_reference_outside_hash_index_cannot_pass(self):
        self.record['interaction']['evidence_ref']='unindexed.json'
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_visual_and_native_draw_evidence_are_both_required(self):
        for field,value in (('draw_calls',0),('visual_review',dict(status='pending'))):
            with self.subTest(field=field):
                record=deepcopy(self.record)
                record['frames'][0][field]=value
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_cli_not_restored_cannot_pass(self):
        for field in ('integer','vfp','temporary_stack','press_consumed','release_consumed'):
            with self.subTest(field=field):
                record=deepcopy(self.record)
                record['interaction']['cli_restore'][field]=False
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_scene_clock_and_exit_flags_form_joint_gate(self):
        for field,value in (('modal',0x23f),('exit_reason',1),('flag1e','01'),('scene',0x70db)):
            with self.subTest(field=field):
                record=deepcopy(self.record)
                record['ui_state'][field]=value
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')
        self.record['clock_valid']='0000'
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_dispatcher_hit_without_visible_return_is_insufficient(self):
        self.record['interaction']['returned']=False
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_stability_requires_128_distinct_observed_ticks(self):
        for ticks in ([200]*128,list(range(127))):
            with self.subTest(count=len(set(ticks))):
                record=deepcopy(self.record)
                record['stable_scan_ticks']=ticks
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_exhausted_or_unbounded_observer_is_rejected(self):
        self.record['observer_budget'][0]['samples']=9
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_failed_owner_request_is_not_guest_failure(self):
        self.record['harness_errors']=[dict(request=10,ok=False)]
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_exit_and_snapshot_must_be_proven(self):
        for field in ('snapshot_ok','log_prefix_verified','quit_accepted','processes_gone'):
            with self.subTest(field=field):
                record=deepcopy(self.record)
                record['owner_exit'][field]=False
                self.assertEqual(self.verdict(record),'INCONCLUSIVE')

    def test_media_must_be_fresh_but_guest_writes_are_allowed(self):
        self.assertEqual(self.verdict(),'PASS')
        self.record['media']['fresh']=False
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_storage_failure_blocks_complete_case(self):
        self.record['storage_chain']['dfs_dispatch_zero']=False
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def test_synthetic_b00e_and_guest_error_cannot_pass(self):
        # Public negative control; no archived camera/VM evidence is bundled.
        self.record['strict_rpc']['transactions'][0]['status']=0xb00e
        self.record['strict_rpc']['events'][-1]['status']=0xb00e
        self.record['strict_rpc']['guest_error']=0x31000002
        self.assertEqual(self.verdict(),'FAIL_CONFIRMED')

    def test_synthetic_early_zero_or_missing_request_cannot_pass(self):
        # A zero from init52 without an actual op29 request remains incomplete.
        self.record['strict_rpc']['transactions']=[]
        self.record['strict_rpc']['events']=self.record['strict_rpc']['events'][:1]
        self.assertEqual(self.verdict(),'INCONCLUSIVE')

    def series(self):
        return [self.record]+[self.make_case(n) for n in range(2,11)]

    def test_only_ten_contiguous_first_attempt_cold_cases_qualify(self):
        records=self.series()
        result=contract.evaluate_series(records,self.manifest)
        self.assertEqual(result['verdict'],'PASS')
        self.assertEqual(result['status'],'candidate_ready_for_review')
        self.assertEqual(result['total_attempts'],10)
        for bad in (records[:9],records[:4]+records[5:],records+[records[0]],list(reversed(records))):
            self.assertNotEqual(contract.evaluate_series(bad,self.manifest)['verdict'],'PASS')

    def test_profile_hash_change_invalidates_series(self):
        records=self.series()
        records[5]['firmware_profile_sha256']='0'*64
        self.assertNotEqual(contract.evaluate_series(records,self.manifest)['verdict'],'PASS')

    def test_series_rejects_duplicate_case_or_medium_and_hidden_failed_attempt(self):
        records=self.series()
        for field,value in (('case_id',records[0]['case_id']),('case_root',records[0]['case_root']),('first_attempt',False)):
            with self.subTest(field=field):
                bad=deepcopy(records)
                bad[4][field]=value
                self.assertNotEqual(contract.evaluate_series(bad,self.manifest)['verdict'],'PASS')
        records[4]['harness_errors']=['timeout']
        self.assertNotEqual(contract.evaluate_series(records,self.manifest)['verdict'],'PASS')

    def test_unfrozen_series_cannot_be_admitted(self):
        records=self.series()
        self.manifest['series_frozen']=False
        self.assertNotEqual(contract.evaluate_series(records,self.manifest)['verdict'],'PASS')


if __name__=='__main__':
    unittest.main()
