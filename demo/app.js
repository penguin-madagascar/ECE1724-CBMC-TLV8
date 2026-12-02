(function () {
    'use strict';

    const byId = id => document.getElementById(id);
    const hex = byte => byte.toString(16).padStart(2, '0').toUpperCase();
    const formatBytes = bytes => bytes.map(hex).join(' ');
    const quantity = (count, noun) => `${count} ${noun}${count === 1 ? '' : 's'}`;
    const modeNames = { verify: 'Proof', cover: 'Coverage', assumptions: 'Assumption reachability' };
    const state = { bytes: [], result: null, selected: 0, preset: 'duplicates', filter: 'verify', run: null };
    const presets = {
        tlv8: [
            { id: 'duplicates', label: 'Repeated tag', bytes: [42, 1, 11, 42, 1, 22, 42, 1, 33] },
            { id: 'normal', label: 'Two records', bytes: [1, 2, 0xaa, 0xbb, 2, 0] },
            { id: 'truncated', label: 'Truncated payload', bytes: [42, 3, 0xaa, 0xbb] },
            { id: 'header', label: 'Truncated header', bytes: [42] },
            { id: 'empty', label: 'Empty input', bytes: [] },
            { id: 'maximum', label: '255-byte payload', bytes: [42, 255, ...Array(255).fill(0x55)] },
        ],
        'ns-ipv4': [
            { id: 'mixed', label: 'Mixed encodings', bytes: [0, 0x81, 0xaa, 10, 0x55, 7, 0x12, 0x34] },
            { id: 'short127', label: 'TvLV 127', bytes: [0, 0xff, ...Array(127).fill(0x55)] },
            { id: 'long128', label: 'TvLV 128', bytes: [0, 0, 128, ...Array(128).fill(0x55)] },
            { id: 'long-small', label: 'Long form, short payload', bytes: [1, 0, 1, 0x4d] },
            { id: 'unknown', label: 'Unknown tag', bytes: [12] },
            { id: 'empty', label: 'Empty input', bytes: [] },
        ],
    };

    function element(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function options() {
        return {
            profile: byId('profile').value,
            mode: byId('mode').value,
            capacity: Number(document.querySelector('input[name="capacity"]:checked').value),
        };
    }

    function renderPresets() {
        byId('presets').replaceChildren(...presets[byId('profile').value].map(preset => {
            const button = element('button', '', preset.label);
            button.type = 'button';
            button.dataset.preset = preset.id;
            button.setAttribute('aria-pressed', String(state.preset === preset.id));
            button.addEventListener('click', () => {
                state.preset = preset.id;
                state.selected = 0;
                byId('hex-input').value = formatBytes(preset.bytes);
                syncPresetSelection();
                renderParse();
            });
            return button;
        }));
    }

    function syncPresetSelection() {
        document.querySelectorAll('#presets button').forEach(button => {
            button.setAttribute('aria-pressed', String(state.preset === button.dataset.preset));
        });
    }

    function selectRecord(index) {
        state.selected = index;
        document.querySelectorAll('.record').forEach(node => {
            node.setAttribute('aria-pressed', String(index >= 0 && Number(node.dataset.record) === index));
        });
        document.querySelectorAll('.byte').forEach(node => {
            node.classList.toggle('selected', index >= 0 && Number(node.dataset.record) === index);
        });
        const record = state.result.records[index];
        byId('selection-note').textContent = record
            ? `Record ${index + 1} · ${record.encoding} · [${record.offset}, ${record.end}) · Value [${record.valueOffset}, ${record.end})`
            : state.result.error ? `The rejected record starts at offset ${state.result.error.offset}. Any remaining bytes have a dashed red outline.`
                : 'Select a record to see its byte range in the input.';
    }

    function renderBytes() {
        const { bytes, result } = state;
        const roles = bytes.map(() => ({ role: 'unread', label: '—', record: -1 }));
        for (const record of result.records) {
            for (let index = record.offset; index < record.end; index += 1) {
                const role = index === record.offset ? 'tag' : index < record.valueOffset ? 'length' : 'value';
                roles[index] = { role, label: { tag: 'T', length: 'L', value: 'V' }[role], record: record.index };
            }
        }
        byId('byte-grid').replaceChildren(...bytes.map((byte, index) => {
            const info = roles[index];
            const isError = result.error && index >= result.error.offset;
            const node = element('span', `byte ${info.role}${isError ? ' error-byte' : ''}`);
            node.dataset.record = info.record;
            node.title = `Offset ${index} · 0x${hex(byte)} · ${isError ? 'rejected record' : info.role}`;
            node.append(element('span', 'offset', index.toString(16).padStart(3, '0')),
                element('strong', '', hex(byte)), element('span', 'role', isError ? 'ERR' : info.label));
            return node;
        }));
        if (!bytes.length) byId('byte-grid').append(element('p', 'byte-empty', 'Empty buffer. There are no bytes to read.'));
    }

    function renderRecords() {
        const { result } = state;
        byId('record-count').textContent = quantity(result.completedRecords, 'complete record');
        byId('records').replaceChildren(...result.records.map(record => {
            const button = element('button', `record${record.retained ? '' : ' dropped'}`);
            button.type = 'button';
            button.dataset.record = record.index;
            const info = element('span');
            info.append(element('strong', '', `Tag ${hex(record.tag)} · L=${record.length}`),
                element('small', '', `${record.encoding} · [${record.offset}, ${record.end})`));
            button.append(element('span', 'record-index', String(record.index + 1).padStart(2, '0')),
                info, element('span', 'record-state', record.retained ? 'Retained' : 'Parsed, then dropped'));
            button.addEventListener('click', () => selectRecord(record.index));
            return button;
        }));
        if (!result.records.length) byId('records').append(element('p', 'empty-state', result.error ? 'No complete records.' : 'An empty sequence contains zero records.'));
    }

    function renderRetention(config) {
        const { result, bytes } = state;
        byId('capacity-label').textContent = config.mode === 'one' ? 'First record' : `K = ${config.capacity}`;
        byId('retained').replaceChildren();
        if (result.error) {
            byId('retained').append(element('p', 'empty-state', 'No retention table is shown for a rejected input.'));
            byId('retention-note').textContent = 'The upstream API leaves output fields unspecified on error. The record list shows how far the model got before the error.';
            return;
        }
        const tags = [...new Set(result.retained.map(record => record.tag))].sort((a, b) => a - b);
        for (const tag of tags) {
            const group = element('div', 'tag-group');
            group.append(element('strong', '', `Tag 0x${hex(tag)} (${tag})`));
            const slots = config.mode === 'one' ? 1 : config.capacity;
            for (let slot = 0; slot < slots; slot += 1) {
                const record = result.retained.find(item => item.tag === tag && item.slot === slot);
                const row = element('div', `slot${record ? '' : ' absent'}`);
                row.append(element('span', 'slot-label', `slot ${slot}`));
                row.append(record ? element('code', '', record.length ? formatBytes(bytes.slice(record.valueOffset, Math.min(record.end, record.valueOffset + 12))) + (record.length > 12 ? ' …' : '') : '∅ Empty value') : element('span', '', 'Unused'));
                group.append(row);
            }
            byId('retained').append(group);
        }
        if (!tags.length) byId('retained').append(element('p', 'empty-state', 'No records to retain.'));
        byId('retention-note').textContent = config.mode === 'one' ? 'The value range uses offsets into the input to represent the pointer returned by the C parser.'
            : `Retained ${quantity(result.retained.length, 'record')} and dropped ${result.dropped} after parsing. Capacity applies separately to each tag.`;
    }

    function explainResult(config) {
        const { result } = state;
        const box = byId('contract-explanation');
        box.classList.toggle('error', Boolean(result.error));
        if (result.error) {
            const error = result.error;
            const reason = error.kind === 'unknown' ? 'The NS IPv4 profile does not define this tag.'
                : `The ${error.kind === 'header' ? 'header' : 'payload'} needs ${quantity(error.needed, 'byte')}. The input supplies ${quantity(error.available, 'byte')}.`;
            box.textContent = `Return value ${result.status}. ${reason} The rejected record starts at offset ${error.offset}.`;
            if (config.mode === 'sequence') {
                box.textContent += ' The parser checks each record even after all slots for its tag are full.';
            }
        } else if (config.mode === 'one') {
            box.textContent = `Return value ${result.status} counts the bytes consumed by the first record. The single-record API allows arbitrary trailing data. This input has ${quantity(result.trailing, 'trailing byte')}.`;
        } else {
            box.textContent = `Return value ${result.status} counts all complete records, including duplicates dropped after the first K occurrences of each tag. The sequence consumed all ${quantity(result.consumed, 'byte')}.`;
        }
    }

    function renderParse() {
        const config = options();
        document.querySelectorAll('input[name="capacity"]').forEach(input => { input.disabled = config.mode === 'one'; });
        try {
            state.bytes = TlvDemo.parseHex(byId('hex-input').value);
        } catch (error) {
            const message = error instanceof RangeError ? 'Shorten the input to 512 bytes or fewer.' : 'Enter complete hexadecimal bytes, such as 2A 01 0B. Use an even number of digits in each group and omit the 0x prefix.';
            byId('input-error').textContent = message;
            byId('input-error').hidden = false;
            byId('hex-input').setAttribute('aria-invalid', 'true');
            byId('truncate').disabled = true;
            byId('parse-status').className = 'status failed';
            byId('parse-status').textContent = 'Invalid input';
            byId('parse-description').textContent = 'Not parsed';
            byId('byte-count').textContent = '—';
            for (const id of ['byte-grid', 'records', 'retained']) byId(id).replaceChildren(element('p', 'empty-state', 'Correct the input to see results.'));
            for (const id of ['selection-note', 'record-count', 'retention-note', 'contract-explanation']) byId(id).textContent = '';
            return;
        }
        byId('input-error').hidden = true;
        byId('hex-input').setAttribute('aria-invalid', 'false');
        byId('truncate').disabled = state.bytes.length === 0;
        state.result = TlvDemo.parse(state.bytes, config);
        state.selected = state.result.records.length ? Math.max(0, Math.min(state.selected, state.result.records.length - 1)) : -1;
        byId('parse-status').className = `status ${state.result.error ? 'failed' : 'passed'}`;
        byId('parse-status').textContent = state.result.error ? `Input rejected · ${state.result.status}` : 'Input accepted';
        byId('parse-description').textContent = config.mode === 'one' ? 'Single record · returns bytes consumed' : 'Full sequence · returns record count';
        byId('byte-count').textContent = quantity(state.bytes.length, 'byte');
        renderBytes();
        renderRecords();
        renderRetention(config);
        selectRecord(state.selected);
        explainResult(config);
    }

    function runName(run) {
        return `${run.profile === 'tlv8' ? 'TLV8' : 'NS IPv4'} · ${run.target === 'osmo-one' ? 'Single record' : 'Sequence'}`;
    }

    function caseName(run) {
        return { arbitrary: 'Arbitrary bytes', 'duplicate-smoke': 'Directed duplicates', tlv255: 'Directed TLV255', tvlv127: 'Directed TvLV127', tvlv128: 'Directed TvLV128' }[run.case] || run.case;
    }

    function runScope(run) {
        return TlvEvidence.directedScopes[run.case] || `N≤${run.bound}`;
    }

    function selectRun(run) {
        state.run = run.id;
        document.querySelectorAll('#evidence-rows tr').forEach(row => {
            row.classList.toggle('selected-run', row.dataset.id === run.id);
            row.querySelector('button').setAttribute('aria-pressed', String(row.dataset.id === run.id));
        });
        byId('cost-mode').textContent = modeNames[run.mode];
        byId('cost-label').textContent = `${runName(run)} / ${runScope(run)} / K=${run.capacity}`;
        byId('cost-time').textContent = `${run.wallSeconds.toFixed(2)} s`;
        byId('cost-memory').textContent = `${(run.peakRssBytes / 1048576).toFixed(1)} MiB`;
        byId('time-bar').style.width = `${Math.min(100, run.wallSeconds / TlvEvidence.environment.timeoutSeconds * 100)}%`;
        byId('memory-bar').style.width = `${Math.min(100, run.peakRssBytes / TlvEvidence.environment.memoryLimitBytes * 100)}%`;
        byId('cost-note').textContent = run.note;
        byId('provenance').replaceChildren();
        for (const [label, value] of [
            ['Configuration', `${run.target} / ${run.profile} / ${run.case}`],
            ['Measured revision', run.revision], ['Raw summary (repository path)', run.source],
            ['Environment', `Linux ARM64 · CBMC ${TlvEvidence.environment.cbmc}`],
        ]) byId('provenance').append(element('dt', '', label), element('dd', '', value));
    }

    function renderEvidence() {
        const runs = TlvEvidence.runs.filter(run => run.mode === state.filter);
        byId('shown-count').textContent = quantity(runs.length, 'selected run');
        document.querySelectorAll('[data-filter]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.filter === state.filter)));
        byId('evidence-rows').replaceChildren(...runs.map(run => {
            const row = element('tr');
            row.dataset.id = run.id;
            const config = element('td');
            const button = element('button', 'run-button');
            button.type = 'button';
            button.append(element('strong', '', runName(run)), element('small', '', `${runScope(run)} · K=${run.capacity} · ${caseName(run)}`));
            button.addEventListener('click', () => selectRun(run));
            config.append(button);
            const verdict = element('td');
            verdict.append(element('span', `status ${run.verdict}`, { passed: 'Passed', failed: 'Failed', unresolved: 'Unresolved' }[run.verdict]));
            const counts = Object.values(run.statusCounts).reduce((sum, count) => sum + count, 0);
            row.append(config, verdict, element('td', '', counts ? String(counts) : '—'), element('td', '', `${run.wallSeconds.toFixed(2)} s`));
            return row;
        }));
        byId('evidence-mode-note').textContent = {
            verify: 'A passing proof satisfies every reported safety, contract and loop-unwinding assertion. A timeout or a killed process leaves the result unresolved.',
            cover: 'Coverage checks which named goals a run can reach. Separate proof runs check memory safety and format conformance.',
            assumptions: 'Reaching both goals, one before and one after an assumption, shows that at least one execution satisfies it. A separate proof checks safety.',
        }[state.filter];
        selectRun(runs.find(run => run.id === state.run) || runs[0]);
    }

    byId('input-form').addEventListener('submit', event => { event.preventDefault(); renderParse(); });
    byId('hex-input').addEventListener('input', () => { state.preset = null; state.selected = 0; syncPresetSelection(); renderParse(); });
    byId('profile').addEventListener('change', () => {
        const preset = presets[byId('profile').value][0];
        state.preset = preset.id;
        state.selected = 0;
        byId('hex-input').value = formatBytes(preset.bytes);
        renderPresets();
        renderParse();
    });
    byId('mode').addEventListener('change', renderParse);
    document.querySelectorAll('input[name="capacity"]').forEach(input => input.addEventListener('change', renderParse));
    byId('truncate').addEventListener('click', () => {
        byId('hex-input').value = formatBytes(state.bytes.slice(0, -1));
        state.preset = null;
        syncPresetSelection();
        renderParse();
    });
    document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => {
        state.filter = button.dataset.filter;
        renderEvidence();
    }));
    byId('download-evidence').addEventListener('click', () => {
        const url = URL.createObjectURL(new Blob([JSON.stringify(TlvEvidence, null, 2) + '\n'], { type: 'application/json' }));
        const link = element('a');
        link.href = url;
        link.download = 'tlv-verification-evidence-2026-11-12.json';
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    });

    // These totals describe the complete reviewed matrix, not the selected rows.
    byId('study-summary').innerHTML = '<span><strong>63</strong> runs</span><span><strong>25</strong> passed</span><span><strong>38</strong> unresolved</span><span><strong>0</strong> failed</span><span class="summary-context">Full matrix · Linux ARM64 · 120 s / 4 GiB</span>';
    byId('scope-note').textContent = `Showing ${quantity(TlvEvidence.runs.length, 'selected run')} from the full matrix in docs/osmocom-results.md at revision ${TlvEvidence.measuredRevision.slice(0, 7)}. Each proof applies within its input bound and assumptions. The long-payload and repeated-tag cases use additional constraints. An unresolved result leaves the property open. Time and memory figures measure the entire verification run.`;
    renderPresets();
    renderParse();
    renderEvidence();
}());
