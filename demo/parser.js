(function (root, factory) {
    'use strict';

    if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.TlvDemo = factory();
    }
}(globalThis, function () {
    'use strict';

    // An explanatory wire-format model, not an invocation of libosmocore or CBMC.
    // Rules: docs/upstream-contract.md and verification/reference.c.
    function parseHex(text) {
        if (typeof text !== 'string') {
            throw new TypeError('Enter hexadecimal text.');
        }
        if (!/^[0-9a-f\s]*$/i.test(text)) {
            throw new SyntaxError('Use hexadecimal digits and whitespace only.');
        }
        const groups = text.trim() ? text.trim().split(/\s+/) : [];
        if (groups.some(group => group.length % 2 !== 0)) {
            throw new SyntaxError('Each byte needs two hexadecimal digits.');
        }
        const hex = groups.join('');
        if (hex.length > 1024) {
            throw new RangeError('The demo accepts at most 512 bytes.');
        }
        const bytes = [];
        for (let offset = 0; offset < hex.length; offset += 2) {
            bytes.push(Number.parseInt(hex.slice(offset, offset + 2), 16));
        }
        return bytes;
    }

    function failure(code, offset, kind, needed, available) {
        return { code, offset, kind, needed, available };
    }

    function decode(bytes, offset, profile) {
        const available = bytes.length - offset;
        if (available === 0) {
            return { error: failure(-1, offset, 'header', 1, 0) };
        }

        const tag = bytes[offset];
        let headerSize;
        let length;
        let encoding;
        if (profile === 'tlv8' || tag <= 6) {
            if (available < 2) {
                return { error: failure(-1, offset, 'header', 2, available) };
            }
            if (profile === 'tlv8') {
                headerSize = 2;
                length = bytes[offset + 1];
                encoding = 'TLV';
            } else if (bytes[offset + 1] >= 128) {
                headerSize = 2;
                length = bytes[offset + 1] - 128;
                encoding = 'TvLV-short';
            } else {
                if (available < 3) {
                    return { error: failure(-1, offset, 'header', 3, available) };
                }
                headerSize = 3;
                length = bytes[offset + 1] * 256 + bytes[offset + 2];
                encoding = 'TvLV-long';
            }
        } else if (tag <= 11) {
            headerSize = 1;
            length = tag <= 9 ? 2 : tag === 10 ? 1 : 5;
            encoding = tag === 10 ? 'TV' : 'Fixed';
        } else {
            return { error: failure(-3, offset, 'unknown', 1, available) };
        }

        if (length > available - headerSize) {
            return {
                error: failure(-2, offset, 'payload', length, available - headerSize),
            };
        }
        return {
            tag, offset, headerSize, length,
            valueOffset: offset + headerSize,
            end: offset + headerSize + length,
            encoding,
        };
    }

    function parse(bytes, { profile = 'tlv8', mode = 'sequence', capacity = 1 } = {}) {
        if (profile !== 'tlv8' && profile !== 'ns-ipv4') {
            throw new RangeError('Choose the tlv8 or ns-ipv4 profile.');
        }
        if (mode !== 'one' && mode !== 'sequence') {
            throw new RangeError('Choose one-record or sequence mode.');
        }
        if (capacity !== 1 && capacity !== 2) {
            throw new RangeError('Retention capacity must be one or two.');
        }
        if (!Array.isArray(bytes) && !(bytes instanceof Uint8Array)) {
            throw new TypeError('Pass an array of byte values.');
        }
        for (const byte of bytes) {
            if (!Number.isInteger(byte) || byte < 0 || byte > 255) {
                throw new TypeError('Each byte must be an integer from 0 to 255.');
            }
        }

        const records = [];
        const retained = [];
        const occurrences = new Array(256).fill(0);
        let consumed = 0;
        let error = null;
        while (consumed < bytes.length || (mode === 'one' && records.length === 0)) {
            const decoded = decode(bytes, consumed, profile);
            if (decoded.error) {
                error = decoded.error;
                break;
            }

            const slot = occurrences[decoded.tag];
            const keep = mode === 'one' || slot < capacity;
            const record = { index: records.length, ...decoded, retained: keep };
            if (keep) {
                record.slot = slot;
                retained.push(record);
            }
            records.push(record);
            occurrences[decoded.tag] += 1;
            consumed = record.end;
            if (mode === 'one') {
                break;
            }
        }

        // Complete prefix records on failure describe this model's scan only;
        // upstream failure outputs have no promised clearing or prefix contract.
        return {
            status: error ? error.code : mode === 'one' ? consumed : records.length,
            records,
            completedRecords: records.length,
            consumed,
            trailing: bytes.length - consumed,
            error,
            retained,
            dropped: records.length - retained.length,
        };
    }

    return { parseHex, parse };
}));
