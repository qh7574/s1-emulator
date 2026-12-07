"""Host-side evidence for the observed group12000/op29 startup RPC.

This module never writes guest state and does not certify physical flash safety.
A response is meaningful only for the outstanding client packet and context.
"""
from copy import deepcopy


class StartupEvidence:
    GROUP = 0x12000
    COMMAND = 0x29
    PENDING = 0xf11e

    def __init__(self):
        self.transactions = []
        self.events = []
        self._pending = {}

    @staticmethod
    def _identity(packet, group, command, context):
        for value in (packet, group, command, *context):
            if type(value) is not int or not 0 <= value <= 0xffffffff:
                raise ValueError('RPC identity fields must be unsigned 32-bit integers')
        if not packet or packet & 3 or len(context) != 2:
            raise ValueError('RPC needs an aligned packet and two context words')
        return (packet, group, command, tuple(context))

    def begin(self, *, packet, group, command, context):
        identity = self._identity(packet, group, command, context)
        if group != self.GROUP or command != self.COMMAND:
            self.events.append(dict(kind='unrelated_request', identity=identity))
            return None
        if packet in self._pending:
            raise ValueError('RPC packet already has a pending transaction')
        transaction = dict(id=len(self.transactions) + 1, packet=packet,
                           group=group, command=command, context=list(context), status=None)
        self.transactions.append(transaction)
        self._pending[packet] = transaction
        self.events.append(dict(kind='request', transaction=transaction['id']))
        return transaction['id']

    def respond(self, *, packet, group, command, context, status):
        identity = self._identity(packet, group, command, context)
        if type(status) is not int or not 0 <= status <= 0xffff:
            raise ValueError('RPC status must be an unsigned halfword')
        transaction = self._pending.get(packet)
        matched = (transaction is not None and group == transaction['group']
                   and command == transaction['command']
                   and list(context) == transaction['context'] and status != self.PENDING)
        self.events.append(dict(kind='response' if matched else 'unmatched_response',
                                identity=identity, status=status,
                                transaction=transaction['id'] if matched else None))
        if not matched:
            return False
        transaction['status'] = status
        del self._pending[packet]
        return True

    def outcome(self, *, endpoint_hit, guest_error=None):
        if type(endpoint_hit) is not bool:
            raise ValueError('endpoint_hit must be an explicit boolean')
        if guest_error is not None and (type(guest_error) is not int
                                        or not 0 <= guest_error <= 0xffffffff):
            raise ValueError('guest error must be an unsigned word or None')
        statuses = [row['status'] for row in self.transactions]
        if guest_error or 0xc201 in statuses:
            outcome, reason = 'observed_failure', 'guest_error_report_or_matched_c201'
        elif not endpoint_hit:
            outcome, reason = 'incomplete', 'startup_endpoint_not_observed'
        elif not statuses:
            outcome, reason = 'incomplete', 'target_rpc_not_observed'
        elif any(value is None for value in statuses):
            outcome, reason = 'incomplete', 'target_rpc_pending'
        elif any(value != 0 for value in statuses):
            outcome, reason = 'incomplete', 'unclassified_guest_status'
        else:
            outcome, reason = 'completed_success', 'matched_zero_response_and_startup_endpoint'
        return dict(scope='observed_group12000_command29_startup', outcome=outcome,
                    reason=reason, endpoint_hit=endpoint_hit, guest_error=guest_error,
                    transactions=deepcopy(self.transactions), events=deepcopy(self.events),
                    physical_flash_safety_verified=False)


def decode_gpa(output):
    """Parse this QEMU's CPU-specific gva2gpa result, preserving >32-bit PA."""
    import re
    value = output.strip()
    if value == 'Unmapped':
        return None
    match = re.fullmatch(r'gpa: (0x[0-9a-fA-F]+)', value)
    if not match:
        raise ValueError(f'Unrecognized gva2gpa result: {output!r}')
    return int(match[1], 16)
