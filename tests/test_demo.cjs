const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { before, test } = require('node:test');

const parserPath = path.join(__dirname, '../demo/parser.js');
let model;

test('the evidence snapshot identifies the complete directed duplicate input domain', () => {
    const context = {};
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../demo/evidence.js'), 'utf8'), context);
    const { directedScopes, runs } = context.TlvEvidence;
    const duplicates = runs.filter(run => run.case === 'duplicate-smoke');
    assert.deepEqual(Array.from(duplicates, run => run.capacity).sort(), [1, 2]);
    assert.equal(directedScopes['duplicate-smoke'], '4 ≤ N ≤ 8 bytes, exactly two records with tag 42, each with a 0–2 byte payload');
});

before(() => {
    assert.doesNotThrow(() => {
        model = require(parserPath);
    }, 'the standalone browser model must be loadable in Node');
});

function parse(bytes, options = {}) {
    return model.parse(bytes, {
        profile: 'tlv8',
        mode: 'sequence',
        capacity: 1,
        ...options,
    });
}

test('the same zero-dependency file exposes its browser API', () => {
    const context = {};
    vm.runInNewContext(fs.readFileSync(parserPath, 'utf8'), context);
    assert.equal(typeof context.TlvDemo.parseHex, 'function');
    assert.equal(typeof context.TlvDemo.parse, 'function');
    assert.equal(context.TlvDemo.parse([42, 0], {
        profile: 'tlv8', mode: 'one', capacity: 1,
    }).status, 2);
});

test('hex input accepts continuous bytes and whitespace between bytes', () => {
    assert.deepEqual(model.parseHex('2a00FF'), [42, 0, 255]);
    assert.deepEqual(model.parseHex(' \n2a\t00 ff\r\n'), [42, 0, 255]);
    assert.deepEqual(model.parseHex(''), []);
    assert.deepEqual(model.parseHex(' \t\n'), []);
});

test('hex input rejects invalid characters and incomplete bytes', () => {
    for (const text of ['0x2a', '2g', '2a,00', '-1', 'f', '2 a', 'abc']) {
        assert.throws(() => model.parseHex(text), { name: 'SyntaxError' }, text);
    }
    assert.throws(() => model.parseHex(null), { name: 'TypeError' });
});

test('hex input accepts exactly 512 bytes and rejects a 513th', () => {
    assert.equal(model.parseHex('ff'.repeat(512)).length, 512);
    assert.throws(() => model.parseHex('00'.repeat(513)), { name: 'RangeError' });
});

test('a complete TLV exposes exact wire offsets and its retained slot', () => {
    const result = parse([42, 2, 0xa1, 0xb2]);
    const record = {
        index: 0, tag: 42, offset: 0, headerSize: 2, length: 2,
        valueOffset: 2, end: 4, encoding: 'TLV', retained: true, slot: 0,
    };
    assert.deepEqual(result, {
        status: 1, records: [record], completedRecords: 1, consumed: 4,
        trailing: 0, error: null, retained: [record], dropped: 0,
    });
});

test('one-record success returns consumed bytes and accepts an arbitrary suffix', () => {
    const result = parse([42, 1, 0x55, 0xff], { mode: 'one', capacity: 2 });
    assert.equal(result.status, 3);
    assert.equal(result.completedRecords, 1);
    assert.equal(result.consumed, 3);
    assert.equal(result.trailing, 1);
    assert.equal(result.records.length, 1);
    assert.equal(result.retained.length, 1);
    assert.equal(result.records[0].slot, 0);
    assert.equal(result.error, null);
});

test('an empty sequence succeeds while an empty single-record call needs a tag', () => {
    assert.deepEqual(parse([]), {
        status: 0, records: [], completedRecords: 0, consumed: 0,
        trailing: 0, error: null, retained: [], dropped: 0,
    });
    const single = parse([], { mode: 'one' });
    assert.equal(single.status, -1);
    assert.deepEqual(single.error, {
        code: -1, offset: 0, kind: 'header', needed: 1, available: 0,
    });
    assert.deepEqual(single.records, []);
    assert.equal(single.consumed, 0);
});

test('all 256 TLV tags allow an empty value at the end of input', () => {
    for (let tag = 0; tag < 256; tag += 1) {
        const result = parse([tag, 0], { mode: 'one' });
        assert.equal(result.status, 2, `tag ${tag}`);
        assert.equal(result.records[0].tag, tag);
        assert.equal(result.records[0].length, 0);
        assert.equal(result.records[0].valueOffset, 2);
        assert.equal(result.records[0].end, 2);
    }
});

test('capacity one retains the first occurrence and still counts all three', () => {
    const result = parse([42, 1, 1, 42, 1, 2, 42, 1, 3]);
    assert.equal(result.status, 3);
    assert.equal(result.completedRecords, 3);
    assert.equal(result.consumed, 9);
    assert.equal(result.dropped, 2);
    assert.deepEqual(result.retained.map(record => record.index), [0]);
    assert.deepEqual(result.records.map(record => record.retained), [true, false, false]);
    assert.equal(Object.hasOwn(result.records[1], 'slot'), false);
});

test('capacity two retains the first two occurrences and still counts all three', () => {
    const result = parse([42, 1, 1, 42, 1, 2, 42, 1, 3], { capacity: 2 });
    assert.equal(result.status, 3);
    assert.equal(result.dropped, 1);
    assert.deepEqual(result.retained.map(record => record.valueOffset), [2, 5]);
    assert.deepEqual(result.retained.map(record => record.slot), [0, 1]);
    assert.equal(Object.hasOwn(result.records[2], 'slot'), false);
});

test('retention capacity belongs to each tag independently', () => {
    const result = parse([42, 0, 7, 0, 42, 0, 7, 0], { capacity: 2 });
    assert.equal(result.status, 4);
    assert.equal(result.dropped, 0);
    assert.deepEqual(result.retained.map(record => [record.tag, record.slot]), [
        [42, 0], [7, 0], [42, 1], [7, 1],
    ]);
});

test('a full tag table still rejects a truncated subsequent payload', () => {
    for (const capacity of [1, 2]) {
        const bytes = [...Array(capacity).fill([42, 0]).flat(), 42, 2, 0x55];
        const result = parse(bytes, { capacity });
        assert.equal(result.status, -2);
        assert.equal(result.completedRecords, capacity);
        assert.equal(result.consumed, capacity * 2);
        assert.equal(result.trailing, 3);
        assert.equal(result.dropped, 0);
        assert.deepEqual(result.error, {
            code: -2, offset: capacity * 2, kind: 'payload', needed: 2, available: 1,
        });
    }
});

test('sequence errors preserve only the complete model prefix', () => {
    const result = parse([9, 0, 9, 0, 42]);
    assert.equal(result.status, -1);
    assert.equal(result.completedRecords, 2);
    assert.equal(result.records.length, 2);
    assert.equal(result.retained.length, 1);
    assert.equal(result.dropped, 1);
    assert.equal(result.consumed, 4);
    assert.equal(result.trailing, 1);
    assert.deepEqual(result.error, {
        code: -1, offset: 4, kind: 'header', needed: 2, available: 1,
    });
});

test('single-record failures have no complete records or consumed prefix', () => {
    for (const bytes of [[42], [42, 2, 0x55]]) {
        const result = parse(bytes, { mode: 'one' });
        assert.ok(result.status < 0);
        assert.deepEqual(result.records, []);
        assert.deepEqual(result.retained, []);
        assert.equal(result.completedRecords, 0);
        assert.equal(result.consumed, 0);
        assert.equal(result.trailing, bytes.length);
        assert.equal(result.dropped, 0);
    }
});

test('TLV length 255 succeeds at 257 bytes and rejects 256', () => {
    const bytes = [255, 255, ...Array(255).fill(0x7f)];
    assert.equal(parse(bytes, { mode: 'one' }).status, 257);
    const short = parse(bytes.slice(0, -1), { mode: 'one' });
    assert.equal(short.status, -2);
    assert.equal(short.error.needed, 255);
    assert.equal(short.error.available, 254);
});

test('NS rejects every unknown tag as soon as its tag byte is available', () => {
    for (let tag = 12; tag < 256; tag += 1) {
        const result = parse([tag], { profile: 'ns-ipv4', mode: 'one' });
        assert.equal(result.status, -3, `tag ${tag}`);
        assert.deepEqual(result.error, {
            code: -3, offset: 0, kind: 'unknown', needed: 1, available: 1,
        });
    }
});

test('NS fixed and TV entries use a one-byte header and configured payload lengths', () => {
    for (const [tag, length, encoding] of [
        [7, 2, 'Fixed'], [8, 2, 'Fixed'], [9, 2, 'Fixed'],
        [10, 1, 'TV'], [11, 5, 'Fixed'],
    ]) {
        const bytes = [tag, ...Array(length).fill(0x22)];
        const result = parse(bytes, { profile: 'ns-ipv4', mode: 'one' });
        assert.equal(result.status, length + 1);
        assert.equal(result.records[0].headerSize, 1);
        assert.equal(result.records[0].length, length);
        assert.equal(result.records[0].encoding, encoding);
        const short = parse(bytes.slice(0, -1), { profile: 'ns-ipv4', mode: 'one' });
        assert.equal(short.status, -2);
        assert.equal(short.error.needed, length);
        assert.equal(short.error.available, length - 1);
    }
});

test('every NS TvLV tag accepts short and long empty values', () => {
    for (let tag = 0; tag <= 6; tag += 1) {
        for (const [bytes, headerSize, encoding] of [
            [[tag, 0x80], 2, 'TvLV-short'], [[tag, 0, 0], 3, 'TvLV-long'],
        ]) {
            const result = parse(bytes, { profile: 'ns-ipv4', mode: 'one' });
            assert.equal(result.status, headerSize);
            assert.equal(result.records[0].length, 0);
            assert.equal(result.records[0].encoding, encoding);
            assert.equal(result.records[0].valueOffset, headerSize);
        }
    }
});

test('TvLV short length 127 succeeds at 129 bytes and rejects 128', () => {
    const bytes = [0, 0xff, ...Array(127).fill(0)];
    const result = parse(bytes, { profile: 'ns-ipv4', mode: 'one' });
    assert.equal(result.status, 129);
    assert.equal(result.records[0].length, 127);
    assert.equal(result.records[0].headerSize, 2);
    const short = parse(bytes.slice(0, -1), { profile: 'ns-ipv4', mode: 'one' });
    assert.equal(short.status, -2);
    assert.equal(short.error.available, 126);
    assert.equal(short.error.needed, 127);
});

test('TvLV long length 128 succeeds at 131 bytes and rejects 130', () => {
    const bytes = [0, 0, 0x80, ...Array(128).fill(0)];
    const result = parse(bytes, { profile: 'ns-ipv4', mode: 'one' });
    assert.equal(result.status, 131);
    assert.equal(result.records[0].length, 128);
    assert.equal(result.records[0].headerSize, 3);
    const short = parse(bytes.slice(0, -1), { profile: 'ns-ipv4', mode: 'one' });
    assert.equal(short.status, -2);
    assert.equal(short.error.available, 127);
    assert.equal(short.error.needed, 128);
});

test('TvLV accepts non-shortest long-form lengths and does not mistake them for short form', () => {
    const result = parse([6, 0, 1, 0xaa], { profile: 'ns-ipv4', mode: 'one' });
    assert.equal(result.status, 4);
    assert.equal(result.records[0].length, 1);
    assert.equal(result.records[0].encoding, 'TvLV-long');
    const large = parse([6, 1, 0], { profile: 'ns-ipv4', mode: 'one' });
    assert.deepEqual(large.error, {
        code: -2, offset: 0, kind: 'payload', needed: 256, available: 0,
    });
});

test('TvLV header errors distinguish missing first and second length bytes', () => {
    for (const [bytes, needed] of [[[0], 2], [[0, 0], 3]]) {
        const result = parse(bytes, { profile: 'ns-ipv4', mode: 'one' });
        assert.deepEqual(result.error, {
            code: -1, offset: 0, kind: 'header', needed, available: bytes.length,
        });
    }
});

test('a mixed NS sequence reports global offsets and a later unknown-tag error', () => {
    const result = parse([0, 0x80, 10, 0x11, 7, 0x22, 0x33, 12], { profile: 'ns-ipv4' });
    assert.equal(result.status, -3);
    assert.equal(result.completedRecords, 3);
    assert.equal(result.consumed, 7);
    assert.equal(result.trailing, 1);
    assert.deepEqual(result.records.map(record => [record.offset, record.valueOffset, record.end]), [
        [0, 2, 2], [2, 3, 4], [4, 5, 7],
    ]);
    assert.equal(result.error.offset, 7);
});

test('successful and failing parses preserve caller-owned bytes and options', () => {
    for (const bytes of [[42, 1, 0x55], [42, 2, 0x55]]) {
        const original = bytes.slice();
        const options = Object.freeze({ profile: 'tlv8', mode: 'sequence', capacity: 2 });
        model.parse(Object.freeze(bytes), options);
        assert.deepEqual(bytes, original);
        const typed = Uint8Array.from(bytes);
        model.parse(typed, options);
        assert.deepEqual(Array.from(typed), original);
    }
});

test('invalid model options and byte values fail immediately', () => {
    for (const options of [{ profile: 'other' }, { mode: 'all' }, { capacity: 3 }]) {
        assert.throws(() => parse([], options), { name: 'RangeError' });
    }
    for (const bytes of [[-1], [256], [1.5], ['00'], null]) {
        assert.throws(() => parse(bytes), { name: 'TypeError' });
    }
});
