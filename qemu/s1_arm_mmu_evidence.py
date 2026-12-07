"""Read-only ARM translation register evidence via this QEMU's GDB XML."""
import xml.etree.ElementTree as ET

_NAMES = ('TTBR', 'TTBCR', 'SCTLR', 'DACR', 'CONTEXTIDR', 'VTTBR', 'VTCR', 'HCR')


def translation_registers(xml, names=_NAMES):
    result = []
    number = None
    for node in ET.fromstring(xml).iter('reg'):
        if 'regnum' in node.attrib:
            number = int(node.attrib['regnum'], 0)
        if number is None:
            raise ValueError('XML feature has no initial register number')
        name = node.attrib['name']
        bitsize = int(node.attrib['bitsize'])
        if any(token in name.upper() for token in names):
            result.append(dict(name=name, bitsize=bitsize, regnum=number))
        number += 1
    return result


def decode_register(raw, bitsize):
    if len(raw) != bitsize // 4:
        raise ValueError('system register response width mismatch')
    try:
        data = bytes.fromhex(raw)
    except ValueError as error:
        raise ValueError('invalid system register response') from error
    return int.from_bytes(data, 'little')


def read_translation_registers(emu, cpu, return_cpu=0, names=_NAMES):
    emu.select_thread(cpu)
    try:
        xml = ''
        offset = 0
        while offset < 0x10000:
            reply = emu.rsp.req(f'qXfer:features:read:system-registers.xml:{offset:x},800')
            if len(reply) < 2 or reply[0] not in 'ml':
                raise ValueError('ARM system register XML unavailable')
            xml += reply[1:]
            offset += len(reply[1:].encode('ascii'))
            if reply[0] == 'l':
                break
        else:
            raise ValueError('ARM system register XML exceeds bound')
        rows = translation_registers(xml, names=names)
        for row in rows:
            raw = emu.rsp.req(f"p{row['regnum']:x}")
            row.update(raw=raw, value=decode_register(raw, row['bitsize']))
        return dict(cpu=cpu, registers=rows, feature_xml=xml)
    finally:
        emu.select_thread(return_cpu)
