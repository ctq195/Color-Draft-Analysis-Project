/* 只读监控面板（独立作用域 .nc-monitor）。默认关闭：未启用时不注入任何节点、不改变既有布局。 */
(function () {
  'use strict';
  var params = new URLSearchParams(location.search);
  var NOVA_CFG = window.NOVA_CONFIG || {};
  // 部署适配：相对 /api 路径可配置为授权解析服务地址；默认空 = 同源。
  var API_BASE = String(window.NOVA_API_BASE != null ? window.NOVA_API_BASE : (NOVA_CFG.API_BASE || '')).replace(/\/+$/, '');
  function apiUrl(p) { return API_BASE && /^\/(?!\/)/.test(p) ? API_BASE + p : p; }
  var forceOn = params.get('monitor') === '1' || NOVA_CFG.MONITOR_ENABLED === true;

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function taskId() { return (location.hash || '').replace(/^#/, '').split('?')[0]; }
  function modeShort(m) { return m === 'mock' ? 'MOCK 合成' : m === 'manual' ? 'MANUAL 人工交接' : 'LIVE 未验证'; }
  function modeClass(m) { return m === 'manual' ? 'manual' : m === 'live' ? 'live' : 'mock'; }

  function api(path, opts) {
    return fetch(apiUrl(path), Object.assign({ headers: { 'Accept': 'application/json' } }, opts || {}));
  }

  function init(cfg) {
    var state = {
      cfg: cfg || {}, view: null, events: [], lastSeq: 0, es: null, pollTimer: null, reconnectTimer: null,
      pollCount: 0, open: false, conn: 'idle', taskId: null, filters: { type: '', severity: '', q: '' },
      expanded: {}
    };
    var root = document.createElement('div');
    root.className = 'nc-monitor';
    root.innerHTML =
      '<button type="button" class="nc-fab mock" data-act="open" title="打开只读监控面板">' +
        '<span class="nc-dot"></span><span>监控</span><span class="nc-fab-mode">MOCK</span>' +
      '</button>' +
      '<div class="nc-overlay" data-act="overlay">' +
        '<aside class="nc-drawer" role="dialog" aria-modal="true" aria-label="只读协作监控面板">' +
          '<div class="nc-head">' +
            '<h2>协作监控 <small>只读 · 不改值 / 不锁定 / 不审批 / 不写订单</small></h2>' +
            '<span class="nc-badge mock" data-el="modeBadge">MOCK</span>' +
            '<button type="button" class="nc-btn icon" data-act="close" title="关闭 (Esc)" aria-label="关闭监控面板">×</button>' +
          '</div>' +
          '<div class="nc-body" data-el="body"></div>' +
          '<div class="nc-foot">' +
            '<span class="nc-muted" data-el="footNote">只读快照；证据定位复用复核台原稿定位。</span>' +
            '<button type="button" class="nc-btn" data-act="export">导出只读快照 JSON</button>' +
          '</div>' +
        '</aside>' +
      '</div>';
    document.body.appendChild(root);
    document.body.classList.add('nc-monitor-on');
    var fab = root.querySelector('.nc-fab');
    var fabMode = root.querySelector('.nc-fab-mode');
    var overlay = root.querySelector('.nc-overlay');
    var body = root.querySelector('[data-el="body"]');
    var badge = root.querySelector('[data-el="modeBadge"]');
    var footNote = root.querySelector('[data-el="footNote"]');

    function setConn(text, cls) {
      state.conn = text;
      var el = root.querySelector('[data-el="conn"]');
      if (el) { el.textContent = text; el.className = 'nc-conn ' + (cls || ''); }
    }

    function applyMode(mode, label) {
      var cls = modeClass(mode);
      fab.className = 'nc-fab ' + cls;
      fabMode.textContent = mode === 'mock' ? 'MOCK' : mode === 'manual' ? 'MANUAL' : 'LIVE';
      badge.className = 'nc-badge ' + cls;
      badge.textContent = modeShort(mode);
      badge.title = label || '';
    }

    function render() {
      var v = state.view;
      if (!v) {
        body.innerHTML = '<div class="nc-empty">尚无监控数据。请先在任务页启动协作，或打开一个已运行的任务。</div>';
        return;
      }
      var run = v.run;
      var mi = v.modeInfo || {};
      var mode = run ? run.mode : ((v.config && v.config.defaultMode) || 'mock');
      applyMode(mode, mi.label || (run && run.modeLabel));
      var modeLabel = mi.label || (run && run.modeLabel) || '';
      var html = '';

      // 运行摘要
      html += '<section class="nc-card"><h3>当前运行</h3>' +
        '<div class="nc-modes"><span class="nc-badge ' + modeClass(mode) + '">' + esc(modeShort(mode)) + '</span>' +
        '<span class="nc-conn ' + (state.conn === 'SSE 已连接' ? 'live' : 'offline') + '" data-el="conn">' +
        esc(state.conn === 'idle' ? '未连接' : state.conn) + '</span></div>' +
        '<p class="nc-muted" style="margin:6px 0 8px;font-size:11px">' + esc(modeLabel) + '</p>' +
        '<dl class="nc-kv">' +
        '<dt>任务</dt><dd>' + esc(v.task.name || '') + ' <span class="nc-mono">' + esc(v.task.id) + '</span></dd>' +
        '<dt>任务状态</dt><dd>' + esc(v.task.status) + ' · rev ' + esc(v.task.rev) + '</dd>' +
        (run ? '<dt>运行</dt><dd><span class="nc-mono">' + esc(run.id) + '</span> · rev ' + esc(run.revision) + ' · ' + esc(run.status) + '</dd>' +
          '<dt>适配器</dt><dd>' + esc(modeLabel) + '</dd>' +
          '<dt>证据/映射</dt><dd>证据 ' + esc(v.evidenceCount || 0) + ' 条 · 工作单 ' + esc(v.workOrders.length) + ' · 回执 ' + esc(v.receipts.length) + '</dd>' +
          (run.error ? '<dt>错误</dt><dd>' + esc(run.error) + '</dd>' : '') +
          ((v.workflow && v.workflow.exists) ? '<dt>联合协议</dt><dd>' + (v.workflow.exit === 0 ? 'workflow verify 通过（exit 0）' : 'workflow verify 失败（exit ' + esc(v.workflow.exit) + '）') + '</dd>' : '') +
          (v.platform && v.platform.exists ? '<dt>协作产物</dt><dd>已映射到复核台草稿（待人工确认/锁定）</dd>' : '') +
          '' : '<dt>运行</dt><dd>尚未启动协作</dd>') +
        '</dl></section>';

      // 10 类健康检查
      var bad = (v.health || []).filter(function (h) { return !h.ok; });
      html += '<section class="nc-card"><h3>确定性异常健康检查（10 类）' + (bad.length ? ' · 异常 ' + bad.length : ' · 全部正常') + '</h3><div class="nc-health">';
      (v.health || []).forEach(function (h) {
        html += '<div class="nc-health-item ' + (h.ok ? 'ok' : 'bad') + '" title="' + esc(JSON.stringify(h.items || [])) + '">' +
          '<span>' + esc(h.label) + '</span><span class="nc-pill">' + (h.ok ? '正常' : esc(h.count) + ' 项') + '</span></div>';
      });
      html += '</div></section>';

      // 五岗泳道
      html += '<section class="nc-card"><h3>五岗工作单</h3><div class="nc-lanes">';
      if (!v.workOrders.length) html += '<div class="nc-empty">暂无工作单。</div>';
      var roles = ['A', 'B', 'C', 'D', 'Q'];
      roles.forEach(function (role) {
        var list = v.workOrders.filter(function (w) { return w.owner === role; });
        var latest = list[list.length - 1];
        var title = ({ A: '跟单审稿员', B: '配色核对员', C: '图案工艺员', D: '物料结构员', Q: '订单质检员' })[role];
        if (!latest) {
          html += '<div class="nc-lane"><span class="nc-role">' + role + '</span><div class="nc-lane-main">' +
            '<div class="nc-lane-title">' + role + ' · ' + title + '</div><div class="nc-lane-sub">尚未派发</div></div>' +
            '<span class="nc-status nc-muted">—</span></div>';
          return;
        }
        var r = (latest.receipts && latest.receipts[latest.receipts.length - 1]) || null;
        var statusCls = latest.status || '';
        html += '<div class="nc-lane ' + esc(statusCls) + '">' +
          '<span class="nc-role">' + role + '</span>' +
          '<div class="nc-lane-main">' +
            '<div class="nc-lane-title">' + role + ' · ' + title + ' · attempt ' + esc(latest.attempt) + (latest.round ? ' · 第 ' + esc(latest.round) + ' 轮' : '') + '</div>' +
            '<div class="nc-lane-sub">' + esc(latest.scope || '') + '</div>' +
            '<div class="nc-lane-sub">' + esc(latest.method || '') + (latest.supersedes ? ' · 替代 ' + esc(latest.supersedes) : '') + '</div>' +
            (r ? '<div class="nc-lane-sub">回执 ' + esc(r.status) + ' / ' + esc(r.finalDecision) + (r.target ? ' → ' + esc(r.target) : '') + ' · verify exit ' + esc(r.verifyExit) + '</div>' : '') +
            (r && r.issues && r.issues.length ? '<ul class="nc-issues">' + r.issues.slice(0, 4).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ul>' : '') +
            (latest.error ? '<div class="nc-lane-sub" style="color:#b3261e">' + esc(latest.error) + '</div>' : '') +
            '<div class="nc-chips">' +
              (latest.inputIds || []).filter(function (id) { return v.mapping && v.mapping[id]; }).slice(0, 12).map(function (id) {
                var local = (v.mapping[id].localRefs || [])[0];
                return local ? '<button type="button" class="nc-chip" data-act="locate" data-local="' + esc(local) + '" data-ev="' + esc(id) + '" title="在复核台定位原稿">' + esc(id) + ' → 第' + esc(v.mapping[id].page) + '页</button>' : '';
              }).join('') +
            '</div>' +
          '</div>' +
          '<span class="nc-status">' + esc(latest.status) + '</span>' +
        '</div>';
      });
      html += '</div></section>';

      // 回执与差异
      if (v.receipts && v.receipts.length) {
        html += '<section class="nc-card"><h3>回执摘要（脱敏）</h3>';
        v.receipts.slice().reverse().slice(0, 12).forEach(function (r) {
          var out = r.output || {};
          html += '<div class="nc-lane ' + (r.status === 'return' ? 'rejected' : 'accepted') + '">' +
            '<span class="nc-role">' + esc(r.owner) + '</span>' +
            '<div class="nc-lane-main"><div class="nc-lane-title">attempt ' + esc(r.attempt) + ' · ' + esc(r.status) + ' · ' + esc(r.finalDecision) +
            (r.target ? ' → 退回 ' + esc(r.target) : '') + ' · verify exit ' + esc(r.verifyExit) + '</div>' +
            (Array.isArray(out.discrepancies) && out.discrepancies.length ? '<ul class="nc-issues">' + out.discrepancies.slice(0, 5).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ul>' : '') +
            '<div class="nc-lane-sub">' + esc(r.nextActionForHuman || '') + '</div>' +
            '</div><span class="nc-status nc-mono">' + esc(String(r.id || '').slice(0, 18)) + '</span></div>';
        });
        html += '</section>';
      }

      // 时间线筛选
      var types = Array.from(new Set(state.events.map(function (e) { return e.type; }))).sort();
      html += '<section class="nc-card"><h3>事件时间线 · ' + state.events.length + ' 条</h3>' +
        '<div class="nc-filters">' +
          '<select data-filter="severity" aria-label="按等级筛选"><option value="">全部等级</option>' +
            ['info', 'warning', 'error'].map(function (s) { return '<option value="' + s + '"' + (state.filters.severity === s ? ' selected' : '') + '>' + s + '</option>'; }).join('') +
          '</select>' +
          '<select data-filter="type" aria-label="按类型筛选"><option value="">全部类型</option>' +
            types.map(function (t) { return '<option value="' + esc(t) + '"' + (state.filters.type === t ? ' selected' : '') + '>' + esc(t) + '</option>'; }).join('') +
          '</select>' +
          '<input data-filter="q" type="search" placeholder="搜索事件内容 / 岗位 / 工作单" value="' + esc(state.filters.q) + '" aria-label="搜索事件">' +
        '</div>' +
        '<ul class="nc-timeline">';
      var shown = state.events.filter(function (e) {
        if (state.filters.severity && e.severity !== state.filters.severity) return false;
        if (state.filters.type && e.type !== state.filters.type) return false;
        if (state.filters.q) {
          var hay = (e.type + ' ' + (e.owner || '') + ' ' + (e.workOrderId || '') + ' ' + JSON.stringify(e.detail || {})).toLowerCase();
          if (hay.indexOf(state.filters.q.toLowerCase()) < 0) return false;
        }
        return true;
      });
      if (!shown.length) html += '<li class="nc-empty">没有符合筛选的事件。</li>';
      shown.slice(-300).forEach(function (e) {
        var d = e.detail || {};
        var text = d.message || d.reason || d.error || d.target || '';
        html += '<li class="nc-event ' + esc(e.severity || 'info') + '">' +
          '<div class="nc-ev-top"><span class="nc-seq">#' + esc(e.seq) + '</span>' +
          '<span class="nc-ev-type">' + esc(e.type) + '</span>' +
          (e.owner ? '<span class="nc-chip" style="cursor:default">' + esc(e.owner) + '</span>' : '') +
          '<span class="nc-ev-time">' + esc(String(e.at || '').replace('T', ' ').replace('+00:00', ' UTC')) + '</span></div>' +
          (text ? '<div class="nc-ev-detail">' + esc(text) + '</div>' : '') +
          (e.workOrderId ? '<div class="nc-ev-detail nc-mono">' + esc(e.workOrderId) + '</div>' : '') +
        '</li>';
      });
      html += '</ul></section>';

      html += '<section class="nc-card"><h3>边界声明</h3><p class="nc-muted" style="margin:0;font-size:11px">' +
        '本面板只读：不提供改值、保存、锁定、解锁、审批、代签或写订单入口。数字员工仅返回工作单回执；' +
        '最终确认、选订购配色、补录商务、超限知悉、锁定、导出与回执均由人工/下游平台完成。' +
        (mode === 'mock' ? ' 当前为合成 mock：回执为确定性合成数据，不代表真实 LangHub 员工执行。' :
          mode === 'manual' ? ' 当前为 manual 人工交接：回执由人工/真实员工带回，经 --pair 校验后流转。' :
            ' 当前为 live：未配置/未实测时立即阻断，不重复消耗积分。') + '</p></section>';

      body.innerHTML = html;
      var sel = body.querySelector('[data-filter="severity"]');
      if (sel) sel.onchange = function () { state.filters.severity = sel.value; render(); };
      var sel2 = body.querySelector('[data-filter="type"]');
      if (sel2) sel2.onchange = function () { state.filters.type = sel2.value; render(); };
      var inp = body.querySelector('[data-filter="q"]');
      if (inp) {
        inp.oninput = function () {
          state.filters.q = inp.value;
          var pos = inp.selectionStart;
          render();
          var again = body.querySelector('[data-filter="q"]');
          if (again) { again.focus(); try { again.setSelectionRange(pos, pos); } catch (_) {} }
        };
      }
    }

    function updateFoot() {
      var v = state.view;
      if (!v) { footNote.textContent = '只读快照；尚无运行。'; return; }
      footNote.textContent = '只读快照 · 模式 ' + modeShort(v.run ? v.run.mode : ((v.config && v.config.defaultMode) || 'mock')) +
        ' · 最新事件 seq ' + state.lastSeq;
    }

    function refreshOverview() {
      var id = taskId();
      state.taskId = id;
      if (!id) {
        state.view = { task: { id: '', name: '未选择任务', status: '—', rev: 0 }, run: null, workOrders: [], receipts: [], health: [], mapping: {}, config: state.cfg };
        render(); updateFoot(); return Promise.resolve();
      }
      return api('/api/tasks/' + encodeURIComponent(id) + '/monitor').then(function (r) {
        if (!r.ok) throw new Error('monitor ' + r.status);
        return r.json();
      }).then(function (v) {
        state.view = v;
        applyMode(v.run ? v.run.mode : ((v.config && v.config.defaultMode) || 'mock'), v.modeInfo && v.modeInfo.label);
        render(); updateFoot();
      }).catch(function () {
        if (!state.view) {
          state.view = { task: { id: id, name: '监控不可用', status: '—', rev: 0 }, run: null, workOrders: [], receipts: [], health: [], mapping: {}, config: state.cfg };
          render();
        }
        setConn('离线/监控接口不可用', 'offline');
      });
    }

    function addEvents(list) {
      var changed = false;
      (list || []).forEach(function (e) {
        if (!state.events.some(function (x) { return x.seq === e.seq; })) {
          state.events.push(e); state.events.sort(function (a, b) { return a.seq - b.seq; }); changed = true;
        }
        if (e.seq > state.lastSeq) state.lastSeq = e.seq;
      });
      return changed;
    }

    function fetchAfter() {
      var id = state.taskId;
      if (!id) return Promise.resolve();
      return api('/api/tasks/' + encodeURIComponent(id) + '/events?after=' + state.lastSeq).then(function (r) {
        if (!r.ok) throw new Error('events ' + r.status);
        return r.json();
      }).then(function (d) {
        var changed = addEvents(d.events || []);
        if (changed) { render(); updateFoot(); }
      });
    }

    function stopStream() {
      if (state.es) { try { state.es.close(); } catch (_) {} state.es = null; }
      if (state.pollTimer) { clearInterval(state.pollTimer); state.pollTimer = null; }
      if (state.reconnectTimer) { clearTimeout(state.reconnectTimer); state.reconnectTimer = null; }
      state.pollCount = 0;
    }

    function startPolling() {
      if (state.pollTimer) return;
      setConn('SSE 断开 · 轮询补齐中', 'offline');
      state.pollTimer = setInterval(function () {
        if (!state.open) return;
        state.pollCount++;
        fetchAfter().catch(function () { setConn('离线/重连中', 'offline'); });
        if (state.pollCount % 3 === 0) refreshOverview();
        if (state.pollCount >= 6) {
          clearInterval(state.pollTimer); state.pollTimer = null; state.pollCount = 0;
          startStream();
        }
      }, 2000);
    }

    function startStream() {
      var id = state.taskId;
      if (!id || typeof EventSource === 'undefined') { startPolling(); return; }
      if (state.es) { try { state.es.close(); } catch (_) {} }
      var url = '/api/tasks/' + encodeURIComponent(id) + '/events/stream?after=' + state.lastSeq;
      var es = new EventSource(apiUrl(url));
      state.es = es;
      es.onopen = function () { setConn('SSE 已连接', 'live'); };
      es.addEventListener('monitor', function (ev) {
        try {
          var e = JSON.parse(ev.data);
          if (addEvents([e])) { render(); updateFoot(); }
          setConn('SSE 已连接', 'live');
        } catch (_) {}
      });
      es.onerror = function () {
        try { es.close(); } catch (_) {}
        if (state.es === es) state.es = null;
        if (state.open) startPolling();
      };
    }

    function ensureConnected() {
      stopStream();
      state.lastSeq = 0; state.events = [];
      refreshOverview().then(function () {
        fetchAfter().catch(function () {}).then(function () {
          if (state.open) startStream();
        });
      });
    }

    function open() {
      state.open = true;
      overlay.classList.add('open');
      ensureConnected();
    }
    function close() {
      state.open = false;
      overlay.classList.remove('open');
      stopStream();
      setConn('已关闭监控连接', '');
      fab.focus && fab.focus();
    }

    root.addEventListener('click', function (ev) {
      var t = ev.target.closest('[data-act]');
      if (!t) return;
      var act = t.getAttribute('data-act');
      if (act === 'open') { open(); return; }
      if (act === 'close') { close(); return; }
      if (act === 'overlay' && ev.target === overlay) { close(); return; }
      if (act === 'locate') {
        var local = t.getAttribute('data-local');
        if (!local) return;
        if (state.open) close();
        if (typeof window.locate === 'function') setTimeout(function () { window.locate(local); }, 60);
        return;
      }
      if (act === 'export') {
        var v = state.view || {};
        var snap = {
          exportedAt: new Date().toISOString(), readOnly: true,
          note: '只读监控快照；模拟/人工回执不代替生产审批。',
          taskId: state.taskId, config: state.cfg, run: v.run || null, modeInfo: v.modeInfo || null,
          task: v.task || null, workOrders: v.workOrders || [], receipts: v.receipts || [],
          health: v.health || [], workflow: v.workflow || null, events: state.events
        };
        var blob = new Blob([JSON.stringify(snap, null, 2)], { type: 'application/json' });
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'monitor-' + (state.taskId || 'task') + '-seq' + state.lastSeq + '.json';
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
        return;
      }
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && state.open) close();
    });
    window.addEventListener('hashchange', function () {
      if (state.open) ensureConnected();
      else { state.events = []; state.lastSeq = 0; state.view = null; refreshOverview(); }
    });

    // 初始：仅更新悬浮入口模式徽标，不自动打开抽屉、不建立 SSE。
    applyMode((state.cfg && state.cfg.defaultMode) || 'mock');
    refreshOverview();
  }

  // 默认关闭：优先看 URL ?monitor=1；否则查询后端开关。关闭时不创建任何节点。
  if (forceOn) {
    init({ defaultMode: 'mock' });
  } else {
    api('/api/monitor/config').then(function (r) { return r.ok ? r.json() : null; }).then(function (cfg) {
      if (cfg && cfg.enabled) init(cfg);
    }).catch(function () { /* 关闭状态：接口不可达时不注入任何东西 */ });
  }
})();
