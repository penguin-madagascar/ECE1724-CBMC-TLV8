(function () {
    'use strict';

    const byId = id => document.getElementById(id);
    const hex = byte => byte.toString(16).padStart(2, '0').toUpperCase();
    const formatBytes = bytes => bytes.map(hex).join(' ');
    const modeNames = { verify: '证明', cover: '覆盖', assumptions: '假设可达性' };
    const state = { bytes: [], result: null, selected: 0, preset: 'duplicates', filter: 'verify', run: null };
    const presets = {
        tlv8: [
            { id: 'duplicates', label: '重复 Tag', bytes: [42, 1, 11, 42, 1, 22, 42, 1, 33] },
            { id: 'normal', label: '普通记录', bytes: [1, 2, 0xaa, 0xbb, 2, 0] },
            { id: 'truncated', label: '载荷截断', bytes: [42, 3, 0xaa, 0xbb] },
            { id: 'header', label: '头部截断', bytes: [42] },
            { id: 'empty', label: '空输入', bytes: [] },
            { id: 'maximum', label: '255 字节 Value', bytes: [42, 255, ...Array(255).fill(0x55)] },
        ],
        'ns-ipv4': [
            { id: 'mixed', label: '混合编码', bytes: [0, 0x81, 0xaa, 10, 0x55, 7, 0x12, 0x34] },
            { id: 'short127', label: 'TvLV 127', bytes: [0, 0xff, ...Array(127).fill(0x55)] },
            { id: 'long128', label: 'TvLV 128', bytes: [0, 0, 128, ...Array(128).fill(0x55)] },
            { id: 'long-small', label: '长形式小长度', bytes: [1, 0, 1, 0x4d] },
            { id: 'unknown', label: '未知 Tag', bytes: [12] },
            { id: 'empty', label: '空输入', bytes: [] },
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
            ? `记录 ${index + 1} · ${record.encoding} · [${record.offset}, ${record.end}) · Value [${record.valueOffset}, ${record.end})`
            : state.result.error ? `失败记录起点 offset = ${state.result.error.offset} · 红色虚线标出未完成部分`
                : '选择一条记录，查看它在输入缓冲区中的区间。';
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
            node.title = `偏移 ${index} · 0x${hex(byte)} · ${isError ? '失败记录' : info.role}`;
            node.append(element('span', 'offset', index.toString(16).padStart(3, '0')),
                element('strong', '', hex(byte)), element('span', 'role', isError ? 'ERR' : info.label));
            return node;
        }));
        if (!bytes.length) byId('byte-grid').append(element('p', 'byte-empty', '空缓冲区 · 没有可读取的字节'));
    }

    function renderRecords() {
        const { result } = state;
        byId('record-count').textContent = `${result.completedRecords} 条完整记录`;
        byId('records').replaceChildren(...result.records.map(record => {
            const button = element('button', `record${record.retained ? '' : ' dropped'}`);
            button.type = 'button';
            button.dataset.record = record.index;
            const info = element('span');
            info.append(element('strong', '', `Tag ${hex(record.tag)} · L=${record.length}`),
                element('small', '', `${record.encoding} · [${record.offset}, ${record.end})`));
            button.append(element('span', 'record-index', String(record.index + 1).padStart(2, '0')),
                info, element('span', 'record-state', record.retained ? '保留' : '已解析 · 丢弃'));
            button.addEventListener('click', () => selectRecord(record.index));
            return button;
        }));
        if (!result.records.length) byId('records').append(element('p', 'empty-state', result.error ? '没有完整记录。' : '空序列包含 0 条记录。'));
    }

    function renderRetention(config) {
        const { result, bytes } = state;
        byId('capacity-label').textContent = config.mode === 'one' ? '首条记录' : `K = ${config.capacity}`;
        byId('retained').replaceChildren();
        if (result.error) {
            byId('retained').append(element('p', 'empty-state', '解析失败，不展示保留表。'));
            byId('retention-note').textContent = '上游 API 未约定失败时的输出表内容。左侧仅解释模型已完成的前缀。';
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
                row.append(record ? element('code', '', record.length ? formatBytes(bytes.slice(record.valueOffset, Math.min(record.end, record.valueOffset + 12))) + (record.length > 12 ? ' …' : '') : '∅ 空 Value') : element('span', '', '未占用'));
                group.append(row);
            }
            byId('retained').append(group);
        }
        if (!tags.length) byId('retained').append(element('p', 'empty-state', '没有需要保留的记录。'));
        byId('retention-note').textContent = config.mode === 'one' ? 'Value 区间对应原输入；教学模型不复制上游指针。'
            : `保留 ${result.retained.length} 条，解析后丢弃 ${result.dropped} 条。容量按 Tag 分别计算。`;
    }

    function explainResult(config) {
        const { result } = state;
        const box = byId('contract-explanation');
        box.classList.toggle('error', Boolean(result.error));
        if (result.error) {
            const error = result.error;
            const reason = error.kind === 'unknown' ? 'Tag 未在当前 NS IPv4 配置中定义'
                : `${error.kind === 'header' ? '头部' : 'Value'}需要 ${error.needed} 字节，实际仅有 ${error.available} 字节`;
            box.textContent = `返回 ${result.status}：${reason}。失败记录起点为偏移 ${error.offset}；即使该 Tag 的保留容量已满，也必须检查后续记录。`;
        } else if (config.mode === 'one') {
            box.textContent = `返回 ${result.status} 表示首条记录消耗的字节数。后续 ${result.trailing} 字节不属于本次单记录解析；该接口允许任意尾随数据。`;
        } else {
            box.textContent = `返回 ${result.status} 表示完整解析的记录总数，包括超出 K 后丢弃的重复记录。已消费 ${result.consumed} 字节，序列没有剩余尾部。`;
        }
    }

    function renderParse() {
        const config = options();
        document.querySelectorAll('input[name="capacity"]').forEach(input => { input.disabled = config.mode === 'one'; });
        try {
            state.bytes = TlvDemo.parseHex(byId('hex-input').value);
        } catch (error) {
            const message = error instanceof RangeError ? '输入超过 512 字节，请缩短后再解析。' : '请输入完整的十六进制字节，例如 2A 01 0B；每组需包含偶数位，不能使用 0x 前缀。';
            byId('input-error').textContent = message;
            byId('input-error').hidden = false;
            byId('hex-input').setAttribute('aria-invalid', 'true');
            byId('truncate').disabled = true;
            byId('parse-status').className = 'status failed';
            byId('parse-status').textContent = '输入格式有误';
            byId('parse-description').textContent = '尚未解析';
            byId('byte-count').textContent = '—';
            for (const id of ['byte-grid', 'records', 'retained']) byId(id).replaceChildren(element('p', 'empty-state', '请先修正输入格式。'));
            for (const id of ['selection-note', 'record-count', 'retention-note', 'contract-explanation']) byId(id).textContent = '';
            return;
        }
        byId('input-error').hidden = true;
        byId('hex-input').setAttribute('aria-invalid', 'false');
        byId('truncate').disabled = state.bytes.length === 0;
        state.result = TlvDemo.parse(state.bytes, config);
        state.selected = state.result.records.length ? Math.max(0, Math.min(state.selected, state.result.records.length - 1)) : -1;
        byId('parse-status').className = `status ${state.result.error ? 'failed' : 'passed'}`;
        byId('parse-status').textContent = state.result.error ? `解析拒绝 · ${state.result.status}` : '解析成功';
        byId('parse-description').textContent = config.mode === 'one' ? '单条记录 · 返回消耗字节数' : '完整序列 · 返回记录总数';
        byId('byte-count').textContent = `${state.bytes.length} bytes`;
        renderBytes();
        renderRecords();
        renderRetention(config);
        selectRecord(state.selected);
        explainResult(config);
    }

    function runName(run) {
        return `${run.profile === 'tlv8' ? 'TLV8' : 'NS IPv4'} · ${run.target === 'osmo-one' ? '单记录' : '序列'}`;
    }

    function caseName(run) {
        return { arbitrary: '任意字节', 'duplicate-smoke': '定向重复 Tag 42', tlv255: '定向 TLV255', tvlv127: '定向 TvLV127', tvlv128: '定向 TvLV128' }[run.case] || run.case;
    }

    function runScope(run) {
        return { tlv255: 'N=256/257', tvlv127: 'N=128/129', tvlv128: 'N=130/131' }[run.case] || `N≤${run.bound}`;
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
            ['配置', `${run.target} / ${run.profile} / ${run.case}`],
            ['测量版本', run.revision], ['原始摘要（仓库相对路径）', run.source],
            ['环境', `Linux ARM64 · CBMC ${TlvEvidence.environment.cbmc}`],
        ]) byId('provenance').append(element('dt', '', label), element('dd', '', value));
    }

    function renderEvidence() {
        const runs = TlvEvidence.runs.filter(run => run.mode === state.filter);
        byId('shown-count').textContent = `精选 ${runs.length} 项`;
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
            verdict.append(element('span', `status ${run.verdict}`, { passed: '通过', failed: '失败', unresolved: '未解决' }[run.verdict]));
            const counts = Object.values(run.statusCounts).reduce((sum, count) => sum + count, 0);
            row.append(config, verdict, element('td', '', counts ? String(counts) : '—'), element('td', '', `${run.wallSeconds.toFixed(2)} s`));
            return row;
        }));
        byId('evidence-mode-note').textContent = {
            verify: '通过要求全部已输出的安全、契约和循环展开断言成立；超时或进程终止均为未解决。',
            cover: '路径覆盖表示命名目标可达，不等同于内存安全或格式正确性证明。',
            assumptions: '假设前后的目标可达说明约束未排除全部执行；不等同于安全证明。',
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
    byId('study-summary').innerHTML = '<span><strong>63</strong>项实验</span><span><strong>25</strong>通过</span><span><strong>38</strong>未解决</span><span><strong>0</strong>失败</span><span class="summary-context">完整矩阵 · Linux ARM64 · 120 s / 4 GiB</span>';
    byId('scope-note').textContent = `展示 ${TlvEvidence.runs.length} 项精选实验；完整统计来自 docs/osmocom-results.md，测量版本 ${TlvEvidence.measuredRevision.slice(0, 7)}。证明仅覆盖各自输入上界与假设；大长度与重复 Tag 案例有定向约束。未解决不表示已证明安全，也不表示发现上游缺陷。耗时与内存包含整个验证设置，非解析器运行性能。`;
    renderPresets();
    renderParse();
    renderEvidence();
}());
