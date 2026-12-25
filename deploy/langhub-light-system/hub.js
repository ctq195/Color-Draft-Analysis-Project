/* CapSpec｜帽款彩稿智能解析平台 · LangHub 轻系统入口脚本 v3（无构建步骤、无外部依赖、无密钥）
 * 首屏为产品封面滚动叙事落地页，点击“进入工作台”后才显示完整工作台。
 * 任务列表点击任务在当前窗口直接打开完整复核台（不再内嵌 iframe）；无后端任务号的离线任务进入轻量操作页。
 * 只有显式配置 API_BASE 且 GET {API_BASE}/jobs 真实返回 200 数组时才视为已连接；不伪造进度与数据。
 * 任务/交接记录沿用 cd.tasks.v1 / cd.handoff.v1 结构，保持与既有数据兼容。 */
(function () {
  'use strict';
  var CFG = window.NOVA_CONFIG || {};
  var LS_SET = 'cd.settings.v1', LS_TASK = 'cd.tasks.v1', LS_HANDOFF = 'cd.handoff.v1', LS_SCROLL = 'cd.scroll.v1';
  var OWNER = 'CapSpec';
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function nowIso() { return new Date().toISOString(); }
  function fmt(iso) { if (!iso) return '—'; var d = new Date(iso); if (isNaN(d)) return String(iso); function p(n) { return n < 10 ? '0' + n : '' + n; } return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds()); }
  function load(k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function trimBase(u) { return String(u || '').trim().replace(/\/+$/, ''); }
  function toast(msg, ms) { var t = $('toast'); t.textContent = msg; t.hidden = false; clearTimeout(toast._t); toast._t = setTimeout(function () { t.hidden = true; }, ms || 2600); }

  var defaults = { apiBase: trimBase(CFG.API_BASE || ''), consoleUrl: trimBase(CFG.CONSOLE_URL || '') };
  var S = {
    settings: Object.assign({}, defaults, load(LS_SET, {})),
    tasks: load(LS_TASK, []),
    handoffs: load(LS_HANDOFF, {}),
    conn: { state: 'checking', ok: false, reason: '', at: '', count: 0 },
    entered: false,
    view: 'landing',
    taskCode: '',
    taskError: '',
    pollTimer: null, pollN: 0,
    listTimer: null, listN: 0,
    hoSelected: '',
    mon: { open: false, taskCode: '', data: null, error: '', errorDetail: '', status: 0, at: '', loading: false }
  };
  S.settings = { apiBase: trimBase(S.settings.apiBase), consoleUrl: trimBase(S.settings.consoleUrl) };
  function apiBase() { return trimBase(S.settings.apiBase); }
  function consoleBase() { return trimBase(S.settings.consoleUrl || S.settings.apiBase); }
  function persistSettings() { save(LS_SET, S.settings); }
  function saveTasks() { if (!save(LS_TASK, S.tasks)) toast('浏览器存储不可用：本次登记仅在当前页面内有效'); }
  function saveHandoffs() { save(LS_HANDOFF, S.handoffs); }

  async function sha256Hex(buf) {
    if (!(window.crypto && crypto.subtle)) return '';
    try { var d = await crypto.subtle.digest('SHA-256', buf); return Array.from(new Uint8Array(d)).map(function (b) { return b.toString(16).padStart(2, '0'); }).join(''); } catch (e) { return ''; }
  }
  function taskBy(code) { return S.tasks.find(function (t) { return t.code === code; }) || null; }
  function eventOf(task, text, extra) { task.events = task.events || []; task.events.push(Object.assign({ at: nowIso(), text: text }, extra || {})); task.updatedAt = nowIso(); }
  function statusChip(st) {
    var cls = 'warn';
    if (/已连接|已提交|待解析|解析中/.test(st)) cls = 'info';
    if (/待复核|已确认|已导入|已收到回执|需平台复核/.test(st)) cls = 'ok';
    if (/失败|拒绝|不可用/.test(st)) cls = 'bad';
    return '<span class="cd-chip ' + cls + '">' + esc(st || '—') + '</span>';
  }

  /* ---------- 连接检测：只有真实 GET /jobs 返回 200 且为 JSON 数组才算已连接 ---------- */
  async function probe(showMsg) {
    var base = apiBase();
    if (!base) { S.conn = { state: 'done', ok: false, reason: '未配置解析服务地址', at: nowIso(), count: 0 }; renderConn(); renderDynamic(); return S.conn; }
    S.conn.state = 'checking'; renderConn();
    var ctl = new AbortController(); var timer = setTimeout(function () { ctl.abort(); }, 6000);
    try {
      var res = await fetch(base + '/jobs', { method: 'GET', headers: { 'Accept': 'application/json' }, signal: ctl.signal, cache: 'no-store' });
      clearTimeout(timer);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var data = await res.json();
      if (!Array.isArray(data)) throw new Error('返回不是任务数组');
      S.conn = { state: 'done', ok: true, reason: '', at: nowIso(), count: data.length };
    } catch (e) {
      clearTimeout(timer);
      var msg = e && e.name === 'AbortError' ? '请求超时（6s）' : (e && e.message ? e.message : String(e));
      S.conn = { state: 'done', ok: false, reason: msg, at: nowIso(), count: 0 };
    }
    renderConn(); renderDynamic();
    if (showMsg) toast(S.conn.ok ? '解析服务已连接' : '未连接：' + S.conn.reason);
    return S.conn;
  }
  function renderConn() {
    var pill = $('connPill'), dot = $('connDot'), txt = $('connText');
    pill.classList.remove('ok', 'bad');
    if (S.conn.state === 'checking') { txt.textContent = '检测中…'; pill.title = '正在检测解析服务'; return; }
    if (S.conn.ok) { pill.classList.add('ok'); txt.textContent = '解析服务已连接'; pill.title = apiBase() + ' · 最近检测 ' + fmt(S.conn.at) + ' · 点击打开连接设置'; }
    else { pill.classList.add('bad'); txt.textContent = '解析服务未连接'; pill.title = (apiBase() ? S.conn.reason : '未配置解析服务地址') + ' · 点击打开连接设置'; }
  }

  /* ---------- 任务存储与新建 ---------- */
  function newCode() { var d = new Date(); function p(n) { return n < 10 ? '0' + n : '' + n; } return 'CD-' + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + Math.random().toString(36).slice(2, 6).toUpperCase(); }

  async function onSubmit(ev) {
    ev.preventDefault();
    var file = $('taskFile').files && $('taskFile').files[0];
    var type = $('taskType').value;
    if (!file) { toast('请选择一份合成彩稿 PDF'); return; }
    if (!/\.pdf$/i.test(file.name)) { toast('只接受 .pdf 文件'); return; }
    if (file.size > 50 * 1024 * 1024) { toast('文件超过 50 MB 上限'); return; }
    var head = new Uint8Array(await file.slice(0, 5).arrayBuffer());
    var magic = String.fromCharCode.apply(null, head);
    if (magic !== '%PDF-') { toast('文件头不是 %PDF-，已拒绝'); return; }
    var btn = $('taskSubmit'); btn.disabled = true; btn.textContent = '处理中…';
    try {
      var buf = await file.arrayBuffer();
      var sha = await sha256Hex(buf);
      var task = {
        code: newCode(), owner: OWNER, createdAt: nowIso(), updatedAt: nowIso(), syntheticOnly: true,
        fileName: file.name, fileSize: file.size, sha256: sha, taskType: type, note: '',
        status: '待连接解析服务', backendBase: '', backendJobId: '', parseRequested: false,
        handoff: { operator: '', state: '待交接', note: '' }, events: []
      };
      eventOf(task, '已登记合成任务（' + file.name + '，' + file.size + ' B，SHA-256 ' + (sha ? sha.slice(0, 12) + '…' : '不可用') + '）');
      if (type === '仅人工交接') {
        task.status = '待人工交接'; eventOf(task, '任务类型为仅人工交接：不提交解析');
      } else if (S.conn.ok && apiBase()) {
        try {
          var fd = new FormData(); fd.append('file', file, file.name);
          var res = await fetch(apiBase() + '/jobs', { method: 'POST', headers: { 'X-Desk': '1' }, body: fd });
          if (!res.ok) { var em = ''; try { em = (await res.json()).detail || ''; } catch (e2) { em = 'HTTP ' + res.status; } throw new Error(em || ('HTTP ' + res.status)); }
          var j = await res.json();
          task.backendBase = apiBase(); task.backendJobId = j.id; task.status = '待解析'; task.parseRequested = true;
          eventOf(task, '已提交授权解析服务，后端任务 ' + j.id + '（待解析）', { backendId: j.id });
          task.status = '解析中';
          var pr = await fetch(apiBase() + '/jobs/' + encodeURIComponent(j.id), { headers: { 'Accept': 'application/json' }, cache: 'no-store' });
          var pj = pr.ok ? await pr.json() : null;
          var prs = await fetch(apiBase() + '/jobs/' + encodeURIComponent(j.id) + '/parse', {
            method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Desk': '1' },
            body: JSON.stringify({ pages: Array.from({ length: (pj && pj.count) || 1 }, function (_, i) { return i + 1; }), ocr: true })
          });
          if (prs.ok) { var po = await prs.json(); task.status = po.status === '解析中' ? '解析中' : (po.status || '解析中'); task.parseKicked = true; eventOf(task, '已请求后端解析（任务 ' + j.id + '）', { backendId: j.id }); }
          else { task.status = '待解析'; eventOf(task, '解析请求未受理（HTTP ' + prs.status + '），可在任务详情重试'); }
        } catch (e) {
          task.status = '待连接解析服务'; task.taskError = '提交后端失败：' + (e.message || e);
          eventOf(task, '提交后端失败：' + (e.message || e) + '；任务仅本地登记，原稿未保留');
          await probe(false);
        }
      } else {
        eventOf(task, '解析服务未连接：仅登记元数据与 SHA-256，原稿未上传、未保留、未解析');
      }
      S.tasks.unshift(task); saveTasks(); S.listN = 0;
      $('taskForm').reset();
      $('uploadHint').textContent = '未连接解析服务时仅登记任务，不解析、不显示假进度。';
      toast('已登记：' + task.code + '（点击任务打开完整复核台）');
      S.taskCode = ''; S.taskError = '';
      if (location.hash) history.replaceState(null, '', location.pathname + location.search);
      setView('home');
      scheduleListPoll();
    } finally { btn.disabled = false; btn.textContent = '开始解析'; }
  }

  /* ---------- 视图切换 ---------- */
  function clearPoll() { if (S.pollTimer) { clearTimeout(S.pollTimer); S.pollTimer = null; } }
  function clearListPoll() { if (S.listTimer) { clearTimeout(S.listTimer); S.listTimer = null; } }
  function enterWorkbench(view) {
    S.entered = true;
    $('view-landing').hidden = true;
    $('workbench').hidden = false;
    window.scrollTo(0, 0);
    save(LS_SCROLL, { y: 0, at: Date.now() });
    setView(view || 'home');
    probe(false);
  }
  function showLanding() {
    clearPoll(); clearListPoll(); S.entered = false; S.view = 'landing'; S.taskCode = '';
    if (location.hash) history.replaceState(null, '', location.pathname + location.search);
    $('workbench').hidden = true;
    $('view-landing').hidden = false;
    window.scrollTo(0, 0);
    queueNarrative();
  }
  function setView(v) {
    S.view = v;
    clearPoll();
    ['home', 'task', 'settings'].forEach(function (k) { $('view-' + k).hidden = k !== v; });
    document.querySelectorAll('.cd-nav button[data-view]').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-view') === v); });
    if (v === 'home') { renderHome(); scheduleListPoll(); }
    else { clearListPoll(); if (v === 'task') renderTask(); if (v === 'settings') renderSettings(); }
  }
  function openTask(code) {
    var t = taskBy(code); if (!t) { toast('未找到任务 ' + code); setView('home'); return; }
    S.taskCode = code; S.taskError = t.taskError || ''; S.pollN = 0;
    if ($('workbench').hidden) { S.entered = true; $('view-landing').hidden = true; $('workbench').hidden = false; }
    setView('task');
    if (location.hash !== '#task=' + encodeURIComponent(code)) history.replaceState(null, '', '#task=' + encodeURIComponent(code));
    if (S.conn.ok && t.backendJobId && t.backendJobId !== 'job-1002') refreshTaskBackend(false);
  }
  function goHome() {
    S.taskCode = ''; S.taskError = '';
    if (location.hash) history.replaceState(null, '', location.pathname + location.search);
    setView('home');
  }

  /* ---------- 工作台首页：点击任务直接打开复核台 ---------- */
  function renderHome() {
    var q = ($('taskSearch').value || '').trim().toLowerCase();
    var rows = S.tasks.filter(function (t) {
      if (!q) return true;
      return (t.code + ' ' + t.fileName + ' ' + (t.taskType || '') + ' ' + (t.backendJobId || '') + ' ' + t.status).toLowerCase().indexOf(q) >= 0;
    });
    $('taskCount').textContent = S.tasks.length ? ('共 ' + S.tasks.length + ' 个' + (q ? ' · 匹配 ' + rows.length + ' 个' : '')) : '';
    $('taskList').innerHTML = rows.length ? rows.map(function (t) {
      var link = consoleLink(t);
      var canParse = S.conn.ok && t.backendJobId && t.backendJobId !== 'job-1002' && /解析失败|待解析/.test(t.status);
      var main = link
        ? '<a class="tr-main" href="' + esc(link) + '" title="直接打开完整复核台">' +
            '<div class="tr-name">' + esc(t.fileName) + '</div>' +
            '<div class="tr-sub">' + esc(t.code) + ' · ' + esc(t.taskType || '') + ' · ' + fmt(t.createdAt) + ' · <span class="tr-go">打开复核台 ↗</span></div>' +
          '</a>'
        : '<button type="button" class="tr-main" data-detail="' + esc(t.code) + '" title="查看任务与离线操作">' +
            '<div class="tr-name">' + esc(t.fileName) + '</div>' +
            '<div class="tr-sub">' + esc(t.code) + ' · ' + esc(t.taskType || '') + ' · ' + fmt(t.createdAt) + (t.backendJobId ? ' · ' + esc(t.backendJobId) : '') + '</div>' +
          '</button>';
      return '<div class="cd-task-row' + (link ? ' is-link' : '') + '" data-code="' + esc(t.code) + '">' +
        main + statusChip(t.status) +
        (canParse ? '<button type="button" class="tr-action" data-parse-task="' + esc(t.code) + '">解析</button>' : '') +
        (link && S.conn.ok ? '<button type="button" class="tr-action" data-monitor-task="' + esc(t.code) + '" title="只读监控">监控</button>' : '') +
        '</div>';
    }).join('') : '<div class="cd-empty">' + (S.tasks.length ? '没有匹配的任务。' : '还没有任务。选择一份合成彩稿 PDF 开始。') + '</div>';
    $('taskList').querySelectorAll('[data-detail]').forEach(function (el) {
      el.addEventListener('click', function () { openTask(el.getAttribute('data-detail')); });
    });
    $('taskList').querySelectorAll('[data-monitor-task]').forEach(function (el) {
      el.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); openMonitor(el.getAttribute('data-monitor-task')); });
    });
    $('taskList').querySelectorAll('[data-parse-task]').forEach(function (el) {
      el.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        var t = taskBy(el.getAttribute('data-parse-task'));
        if (t) parseBackend(t, false).then(function () { if (S.view === 'home') { renderHome(); scheduleListPoll(); } });
      });
    });
  }

  /* ---------- 首页待解析任务轮询（不上传、不伪造进度） ---------- */
  function pendingTasks() {
    return S.tasks.filter(function (t) { return t.backendJobId && t.backendJobId !== 'job-1002' && /待解析|解析中/.test(t.status || ''); });
  }
  function scheduleListPoll() {
    clearListPoll();
    if (!S.entered || S.view !== 'home' || !S.conn.ok || S.listN >= 60) return;
    if (!pendingTasks().length) return;
    S.listN++;
    S.listTimer = setTimeout(async function () {
      S.listTimer = null;
      if (!S.entered || S.view !== 'home' || !S.conn.ok) return;
      var pend = pendingTasks();
      if (!pend.length) return;
      for (var i = 0; i < pend.length; i++) {
        var t = pend[i];
        try {
          var res = await fetch(apiBase() + '/jobs/' + encodeURIComponent(t.backendJobId), { headers: { 'Accept': 'application/json' }, cache: 'no-store' });
          if (!res.ok) continue;
          var j = await res.json();
          var remote = j.status || '';
          if (/待复核|已确认|已导入|需平台复核|解析中|解析失败/.test(remote)) {
            if (t.status !== remote) {
              t.status = remote; eventOf(t, '后端状态同步：' + remote, { backendId: j.id }); saveTasks();
            }
          } else if (remote === '待解析' && t.parseRequested && !t.parseKicked) {
            await parseBackend(t, true);
          }
        } catch (e) { /* 网络暂不可达时下轮重试 */ }
      }
      if (S.view === 'home' && S.entered) renderHome();
      scheduleListPoll();
    }, 2500);
  }

  /* ---------- 任务详情 ---------- */
  function consoleLink(task) {
    var b = consoleBase();
    if (!b || !task || !task.backendJobId || task.backendJobId === 'job-1002') return '';
    var back = '';
    try {
      // 平台嵌入壳会把文档地址改写为带 noumi_static_version/_noumi_document 的版本化地址；
      // 返回工作台时只带规范入口地址，避免顶层打开版本化地址出现空白页。
      var u = new URL(location.href); u.hash = '';
      u.searchParams.delete('noumi_static_version'); u.searchParams.delete('_noumi_document');
      back = u.href;
    } catch (e) { back = (location.href || '').split('#')[0].split('?')[0]; }
    if (!/^https?:\/\//i.test(back)) back = 'https://www.langhub.cn/light-systems/ls-f1fec5ed2316a809d6ffd4029047d607/';
    return b + '/?from=capspec&back=' + encodeURIComponent(back) + '&v=20261224f#' + encodeURIComponent(task.backendJobId);
  }
  function renderTask() {
    var t = taskBy(S.taskCode); if (!t) { setView('home'); return; }
    $('taskTitle').textContent = t.fileName;
    $('taskStatusChip').innerHTML = statusChip(t.status);
    $('taskMeta').textContent = t.code + ' · ' + (t.taskType || '—') + ' · 登记 ' + fmt(t.createdAt) + (t.backendJobId ? ' · 后端 ' + t.backendJobId : '');

    var link = consoleLink(t), html = '';
    if (t.backendJobId && t.backendJobId !== 'job-1002') {
      if (S.conn.ok && link) {
        html += '<a class="cd-primary" id="actOpen" href="' + esc(link) + '">打开完整复核台 ↗</a>';
      }
      if (S.conn.ok) {
        var parsed = /待复核|已确认|已导入|需平台复核/.test(t.status);
        var parsing = /解析中/.test(t.status);
        if (!parsed) html += '<button type="button" id="actParse"' + (parsing ? ' disabled' : '') + '>' + (parsing ? '解析中…' : (t.status === '解析失败' ? '重试解析' : '开始解析')) + '</button>';
        html += '<button type="button" id="actRefresh">刷新状态</button>';
        html += '<button type="button" id="actMonitor">只读监控</button>';
        if (!link) html += '<button type="button" id="actSettings">连接设置</button>';
      } else {
        html += '<button type="button" class="cd-primary" id="actRecheck">重新检测</button><button type="button" id="actSettings">连接设置</button><button type="button" id="actHandoff">离线交接包</button>';
      }
    } else {
      html += '<button type="button" class="cd-primary" id="actRecheck">重新检测</button><button type="button" id="actSettings">连接设置</button><button type="button" id="actHandoff">离线交接包</button>';
    }
    $('taskActions').innerHTML = html;

    var notice = '';
    if (S.taskError) notice = S.taskError;
    else if (!S.conn.ok) notice = '解析服务未连接：当前仅登记任务，可导出离线交接包或去连接设置。';
    else if (!t.backendJobId || t.backendJobId === 'job-1002') notice = '该任务没有后端任务号（登记时未连接或仅人工交接）。用同一合成 PDF 新建任务即可解析复核。';
    else if (/解析中/.test(t.status)) notice = '后端解析中，状态会自动刷新；解析完成后点击任务即可打开复核台。';
    else if (/待复核|已确认|已导入|需平台复核/.test(t.status)) notice = '解析完成：点击“打开完整复核台”或返回任务列表点击任务，直接在当前窗口复核。';
    else notice = '复核台在当前窗口直接打开，不内嵌。';
    $('taskNotice').textContent = notice;
    bindTaskActions(t);
  }
  function bindTaskActions(t) {
    var on = function (id, fn) { var el = $(id); if (el) el.onclick = fn; };
    on('actRecheck', function () { S.taskError = ''; probe(true).then(function () { if (S.view === 'task') renderTask(); }); });
    on('actSettings', function () { setView('settings'); });
    on('actRefresh', function () { refreshTaskBackend(true); });
    on('actParse', function () { parseBackend(t, false); });
    on('actHandoff', function () { openHandoff(t.code); });
    on('actMonitor', function () { openMonitor(t.code); });
  }
  function scheduleRefresh() {
    clearPoll();
    if (S.pollN >= 30) return;
    S.pollN++;
    S.pollTimer = setTimeout(function () {
      S.pollTimer = null;
      if (S.view === 'task' && S.entered) refreshTaskBackend(false);
    }, 2500);
  }
  async function refreshTaskBackend(showMsg) {
    var t = taskBy(S.taskCode); if (!t || !t.backendJobId || !apiBase()) return;
    if (t.backendJobId === 'job-1002') { S.taskError = '该任务来自合成冒烟数据，没有真实后端任务'; renderTask(); return; }
    try {
      var res = await fetch(apiBase() + '/jobs/' + encodeURIComponent(t.backendJobId), { headers: { 'Accept': 'application/json' }, cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var j = await res.json();
      var remote = j.status || '未知';
      S.taskError = '';
      if (/待复核|已确认|已导入|需平台复核|解析中|解析失败/.test(remote)) {
        if (t.status !== remote) { t.status = remote; eventOf(t, '后端状态同步：' + remote, { backendId: j.id }); saveTasks(); }
      }
      if (remote === '待解析' && t.parseRequested && !t.parseKicked) { await parseBackend(t, true); return; }
      if (S.view === 'task' && S.taskCode === t.code) renderTask();
      if (showMsg) toast('后端状态：' + remote);
      if (/待解析|解析中/.test(remote) || /待解析|解析中/.test(t.status)) scheduleRefresh();
    } catch (e) {
      S.taskError = '读取后端状态失败：' + (e.message || e) + '（请确认后端已运行且允许当前来源跨域）';
      if (S.view === 'task') renderTask();
      if (showMsg) toast('读取失败：' + (e.message || e));
    }
  }
  async function parseBackend(t, silent) {
    if (!t || !t.backendJobId || !apiBase()) return;
    if (!S.conn.ok) { toast('解析服务未连接'); return; }
    S.taskError = '';
    try {
      var r0 = await fetch(apiBase() + '/jobs/' + encodeURIComponent(t.backendJobId), { headers: { 'Accept': 'application/json' }, cache: 'no-store' });
      var pages = 1;
      if (r0.ok) {
        var j0 = await r0.json(); pages = j0.count || 1;
        if (/待复核|已确认|已导入|需平台复核/.test(j0.status || '')) {
          t.status = j0.status; saveTasks();
          if (S.view === 'task') renderTask();
          if (!silent) toast('后端已解析：' + j0.status);
          return;
        }
      }
      var res = await fetch(apiBase() + '/jobs/' + encodeURIComponent(t.backendJobId) + '/parse', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Desk': '1' },
        body: JSON.stringify({ pages: Array.from({ length: pages }, function (_, i) { return i + 1; }), ocr: true })
      });
      if (!res.ok) { var d = ''; try { d = (await res.json()).detail || ''; } catch (e2) { d = 'HTTP ' + res.status; } throw new Error(d || 'HTTP ' + res.status); }
      var out = await res.json();
      t.status = out.status === '解析中' ? '解析中' : (out.status || '解析中');
      t.parseRequested = true; t.parseKicked = true;
      eventOf(t, '已请求后端解析（任务 ' + out.id + '，全部 ' + pages + ' 页）', { backendId: out.id });
      saveTasks(); S.pollN = 0;
      if (S.view === 'task') renderTask();
      if (!silent) toast('已提交解析');
      scheduleRefresh();
    } catch (e) {
      S.taskError = '解析请求失败：' + (e.message || e);
      eventOf(t, '请求后端解析失败：' + (e.message || e)); saveTasks();
      if (S.view === 'task') renderTask();
      if (!silent) toast('解析失败：' + (e.message || e));
    }
  }

  /* ---------- 离线交接包（低频可选） ---------- */
  function openHandoff(code) {
    S.hoSelected = code || S.taskCode || (S.tasks[0] && S.tasks[0].code) || '';
    $('hoMsg').textContent = ''; $('hoRaw').value = ''; $('hoFile').value = '';
    renderHandoff(); $('handoffRoot').hidden = false; document.body.style.overflow = 'hidden';
  }
  function closeHandoff() { $('handoffRoot').hidden = true; document.body.style.overflow = ''; }
  function renderHandoff() {
    var sel = $('hoTask'), cur = S.hoSelected || '';
    if (!S.tasks.length) sel.innerHTML = '<option value="">（暂无任务）</option>';
    else {
      sel.innerHTML = S.tasks.map(function (t) { return '<option value="' + esc(t.code) + '"' + (t.code === cur ? ' selected' : '') + '>' + esc(t.code + ' · ' + t.fileName) + '</option>'; }).join('');
      if (!cur) { S.hoSelected = S.tasks[0].code; }
    }
    var t = taskBy(S.hoSelected), list = (t && S.handoffs[t.code]) || [];
    $('hoFiles').innerHTML = list.length ? list.map(function (h) {
      return '<div class="cd-file-row"><b>' + (h.kind === 'dispatch' ? '派工单' : '回执') + '</b><span>' + fmt(h.importedAt) + ' · SHA-256 ' + esc((h.sha256 || '—').slice(0, 12)) + '…</span><button type="button" data-view-raw="' + esc(h.id) + '">查看</button></div><pre class="cd-pre" id="raw-' + esc(h.id) + '" hidden style="font-size:12px;overflow:auto;max-height:160px">' + esc(h.raw) + '</pre>';
    }).join('') : '<p class="cd-hint">暂无已入档文件。</p>';
    $('hoFiles').querySelectorAll('[data-view-raw]').forEach(function (b) { b.onclick = function () { var p = $('raw-' + b.getAttribute('data-view-raw')); if (p) p.hidden = !p.hidden; }; });
  }
  async function importHandoff(kind, text) {
    var t = taskBy(S.hoSelected); if (!t) { toast('请先选择任务'); return; }
    var raw = String(text || '').trim(); if (!raw) { toast('请粘贴或选择 JSON 文件'); $('hoMsg').textContent = '请粘贴或选择 JSON 文件'; return; }
    var obj; try { obj = JSON.parse(raw); } catch (e) { $('hoMsg').textContent = 'JSON 解析失败：' + e.message; return; }
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) { $('hoMsg').textContent = '仅接受 JSON 对象原文'; return; }
    var sha = await sha256Hex(new TextEncoder().encode(raw));
    var summary = kind === 'dispatch' ? '键：' + Object.keys(obj).slice(0, 6).join(', ') : ('owner ' + (obj.owner || '—') + ' · status ' + (obj.status || '—'));
    var rec = { id: 'H' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), kind: kind, raw: raw, sha256: sha, summary: summary, importedAt: nowIso(), note: '仅原文入档' };
    S.handoffs[t.code] = S.handoffs[t.code] || []; S.handoffs[t.code].unshift(rec); saveHandoffs();
    if (kind === 'receipt') t.handoff.state = '已收到回执';
    eventOf(t, '已入档' + (kind === 'dispatch' ? '派工单' : '回执') + '原文 SHA-256 ' + (sha || '').slice(0, 12) + '…', { handoffId: rec.id });
    saveTasks(); $('hoRaw').value = ''; $('hoMsg').textContent = '已入档：' + rec.id; toast('已入档原文');
    renderHandoff();
  }
  function exportHandoff() {
    var t = taskBy(S.hoSelected); if (!t) { toast('请先选择任务'); return; }
    var pack = {
      schema: 'capspec.handoff.v1', exportedAt: nowIso(), syntheticData: true,
      notice: '仅合成数据交接包：由人工在授权主机继续处理；本包不是订单契约、不是解析结果，不代表已导入平台。',
      task: { code: t.code, fileName: t.fileName, fileSize: t.fileSize, sha256: t.sha256, taskType: t.taskType, note: t.note || '', status: t.status, backendJobId: t.backendJobId || '', createdAt: t.createdAt },
      handoff: t.handoff, events: t.events || [],
      files: (S.handoffs[t.code] || []).map(function (h) { return { kind: h.kind, sha256: h.sha256, importedAt: h.importedAt, raw: h.raw }; })
    };
    download('capspec-handoff-' + t.code + '.json', JSON.stringify(pack, null, 2));
    eventOf(t, '已导出离线交接包 capspec-handoff-' + t.code + '.json'); saveTasks();
    $('hoMsg').textContent = '已导出 capspec-handoff-' + t.code + '.json'; toast('已导出交接包');
  }
  function download(name, text) {
    var blob = new Blob([text], { type: 'application/json' }); var url = URL.createObjectURL(blob);
    var a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }

  /* ---------- 连接设置 ---------- */
  function renderSettings() {
    $('setApi').value = apiBase(); $('setConsole').value = trimBase(S.settings.consoleUrl);
    if (S.conn.state === 'done') $('setMsg').textContent = S.conn.ok ? ('已连接 · ' + fmt(S.conn.at)) : ('未连接：' + (apiBase() ? S.conn.reason : '未配置地址'));
  }
  async function saveSettings() {
    var api = trimBase($('setApi').value), con = trimBase($('setConsole').value);
    if (api && !/^https?:\/\//i.test(api)) { $('setMsg').textContent = '地址需以 http:// 或 https:// 开头'; return; }
    if (con && !/^https?:\/\//i.test(con)) { $('setMsg').textContent = '复核台地址需以 http:// 或 https:// 开头'; return; }
    S.settings = { apiBase: api, consoleUrl: con }; persistSettings();
    $('setMsg').textContent = '正在检测…';
    await probe(false);
    $('setMsg').textContent = S.conn.ok ? ('已保存 · 连接成功 · ' + fmt(S.conn.at)) : ('已保存 · 未连接：' + S.conn.reason);
    renderConn(); if (S.view === 'task') renderTask();
    if (S.view === 'home') { renderHome(); scheduleListPoll(); }
  }
  function clearSettings() {
    S.settings = Object.assign({}, defaults, { apiBase: '', consoleUrl: '' });
    try { localStorage.removeItem(LS_SET); } catch (e) { }
    renderSettings(); $('setMsg').textContent = '已清除本浏览器设置，恢复默认配置'; probe(false);
  }

  /* ---------- 只读监控抽屉 ---------- */
  function monModeOf(v) {
    if (!v) return { mode: '—', cls: '' };
    if (v.fallback) return { mode: '只读', cls: '' };
    var m = String((v.run && v.run.mode) || (v.modeInfo && v.modeInfo.mode) || (v.config && v.config.defaultMode) || '').toUpperCase();
    if (m.indexOf('LIVE') >= 0) return { mode: 'LIVE', cls: 'live' };
    if (m.indexOf('MANUAL') >= 0) return { mode: 'MANUAL', cls: 'manual' };
    return { mode: m ? 'MOCK' : '—', cls: 'mock' };
  }
  function setMonBadge(text, cls) { var b = $('monMode'); b.textContent = text; b.className = 'cd-mode ' + cls; }
  function openMonitor(code) {
    S.mon.open = true; S.mon.taskCode = code || S.taskCode || '';
    if (!S.mon.taskCode) { var t = taskBy(S.taskCode) || S.tasks[0]; if (t) S.mon.taskCode = t.code; }
    $('monitorRoot').hidden = false; document.body.style.overflow = 'hidden';
    renderMonShell(); loadMonitor();
  }
  function closeMonitor() { S.mon.open = false; $('monitorRoot').hidden = true; document.body.style.overflow = ''; }
  function renderMonShell() {
    var sel = $('monTask');
    if (S.tasks.length) sel.innerHTML = S.tasks.map(function (t) { return '<option value="' + esc(t.code) + '"' + (t.code === S.mon.taskCode ? ' selected' : '') + '>' + esc(t.code + ' · ' + t.fileName) + '</option>'; }).join('');
    else sel.innerHTML = '<option value="">（暂无登记任务）</option>';
  }
  async function readHttpError(res, label) {
    var text = '';
    try { text = await res.text(); } catch (e) { text = ''; }
    var detail = '';
    try { var obj = JSON.parse(text); detail = obj.detail || obj.message || obj.error || ''; } catch (e) { detail = text; }
    if (detail && typeof detail !== 'string') detail = JSON.stringify(detail);
    detail = String(detail || '').trim().slice(0, 200);
    return { status: res.status, label: label, detail: detail || res.statusText || '请求失败' };
  }
  async function loadMonitor() {
    var t = taskBy(S.mon.taskCode), body = $('monBody'); var exp = $('monExport');
    S.mon.data = null; S.mon.error = ''; S.mon.errorDetail = ''; S.mon.status = 0; S.mon.at = ''; S.mon.fallback = false; exp.disabled = true;
    if (!t) { setMonBadge('—', ''); body.innerHTML = '<div class="cd-empty">还没有任务。</div>'; return; }
    if (!S.conn.ok || !apiBase()) { setMonBadge('—', ''); body.innerHTML = '<div class="cd-empty">解析服务未连接，暂无监控数据。</div>'; return; }
    if (!t.backendJobId || t.backendJobId === 'job-1002') { setMonBadge('—', ''); body.innerHTML = '<div class="cd-empty">该任务没有后端任务号，暂无运行记录。</div>'; return; }
    S.mon.loading = true; body.innerHTML = '<div class="cd-empty">正在读取…</div>';
    var base = apiBase() + '/api/tasks/' + encodeURIComponent(t.backendJobId);
    try {
      var rs = await Promise.all([
        fetch(base + '/monitor', { headers: { 'Accept': 'application/json' }, cache: 'no-store' }),
        fetch(base + '/events', { headers: { 'Accept': 'application/json' }, cache: 'no-store' })
      ]);
      var v = null, ev = null, vErr = '', evErr = '', vStatus = 0, vDetail = '';
      if (rs[0].ok) { try { v = await rs[0].json(); } catch (e) { vErr = 'monitor JSON 异常'; } }
      else { var mErr = await readHttpError(rs[0], 'monitor'); vErr = '后端返回 HTTP ' + mErr.status + (mErr.detail && mErr.detail !== 'Not Found' ? '：' + mErr.detail : (mErr.detail ? '：' + mErr.detail : '')); vStatus = mErr.status; vDetail = mErr.detail; }
      if (rs[1].ok) { try { ev = await rs[1].json(); } catch (e) { evErr = 'events JSON 异常'; } }
      else { var eErr = await readHttpError(rs[1], 'events'); evErr = 'events HTTP ' + eErr.status; }
      // 旧版后端没有 /api/tasks/{id}/monitor 集成路由（404 Not Found）：
      // 改用既有 GET /jobs/{id} 读取任务真实状态与事件，提供只读降级视图，避免监控完全不可用。
      if (!v && vStatus === 404 && /^not found$/i.test(String(vDetail || '').trim())) {
        try {
          var jr = await fetch(apiBase() + '/jobs/' + encodeURIComponent(t.backendJobId), { headers: { 'Accept': 'application/json' }, cache: 'no-store' });
          if (jr.ok) {
            var jd = await jr.json();
            var jEv = Array.isArray(jd.events) ? jd.events : [];
            v = {
              fallback: true, readOnly: true,
              task: { id: jd.id, name: jd.name, count: jd.count, status: jd.status, rev: jd.rev },
              run: { id: jd.id, status: jd.status, stage: '任务状态', updatedAt: (jEv[0] && jEv[0].at) || '', mode: '' },
              modeInfo: { note: '旧版后端，仅任务状态与事件' },
              config: {}, roles: null
            };
            ev = jEv.map(function (x) {
              var d = x.detail;
              if (d && typeof d !== 'string') d = JSON.stringify(d);
              return { at: x.at || '', type: x.status || '', text: d || x.status || '' };
            });
            vErr = ''; evErr = ''; S.mon.fallback = true;
          }
        } catch (e) { /* 保留原始 404 错误提示 */ }
      }
      if (!v && !ev) {
        S.mon.error = '读取只读监控失败：' + vErr; S.mon.status = vStatus; S.mon.errorDetail = vDetail; S.mon.at = nowIso();
        setMonBadge('—', ''); renderMonitorError(t); S.mon.loading = false; return;
      }
      S.mon.data = { monitor: v, events: ev, at: nowIso() }; S.mon.at = nowIso();
      S.mon.error = [vErr, evErr].filter(Boolean).join(' / ');
      S.mon.status = vStatus; S.mon.errorDetail = vDetail; S.mon.loading = false;
      exp.disabled = false; renderMonitorBody(t, v, ev);
    } catch (e) {
      S.mon.loading = false; S.mon.error = '读取只读监控失败：' + (e.message || e); S.mon.at = nowIso();
      setMonBadge('—', ''); renderMonitorError(t);
    }
  }
  function renderMonitorError(t) {
    var hint = '';
    if (S.mon.status === 404) {
      var d = String(S.mon.errorDetail || '').trim();
      if (!d || /^not found$/i.test(d)) hint = '后端未找到该监控接口：可能是正在运行的解析服务版本过旧或未重启。请用最新代码与 start.ps1 重启后端后重试。';
      else hint = '后端未找到该任务：请确认任务编号与后端数据目录一致，或从任务列表重新提交该合成彩稿。';
    }
    else if (!S.mon.status) hint = '无法连接解析服务，请确认后端已启动且允许当前来源跨域。';
    $('monBody').innerHTML = '<div class="cd-mon-err">' + esc(S.mon.error) + '<small>' + esc(hint) + '</small></div>' +
      '<p class="cd-hint">任务 ' + esc(t.code) + ' · 请求 GET /api/tasks/' + esc(t.backendJobId) + '/monitor · ' + fmt(S.mon.at) + '</p>' +
      '<div class="cd-row"><button type="button" id="monRetry">重试</button></div>';
    var r = $('monRetry'); if (r) r.onclick = loadMonitor;
  }
  function renderMonitorBody(t, v, ev) {
    var m = monModeOf(v); setMonBadge(m.mode, m.cls);
    var html = '';
    if (S.mon.error) html += '<div class="cd-mon-err">' + esc(S.mon.error) + '</div>';
    if (v && v.fallback) html += '<div class="cd-hint">当前运行的后端版本较旧，未提供完整只读监控接口；已从任务接口读取真实状态与事件（只读）。重启后端并加载最新代码后可查看完整监控视图。</div>';
    html += '<p class="cd-hint">' + esc(t.code) + ' · 后端 ' + esc(t.backendJobId) + ' · 读取于 ' + fmt(S.mon.at) + '</p>';
    if (v) {
      var run = v.run || {};
      var modeNote = (v.modeInfo && (v.modeInfo.label || v.modeInfo.note)) || run.modeLabel || '';
      if (!run.mode && !v.fallback && m.mode !== '—') modeNote = '默认模式，后端尚未产生运行记录（无模拟进度）' + (modeNote ? ' · ' + modeNote : '');
      html += '<div class="cd-mon-sec"><h3>运行状态</h3><dl class="cd-mon-kv">' +
        '<dt>状态</dt><dd>' + esc(run.status || v.status || '尚未运行') + '</dd>' +
        '<dt>阶段</dt><dd>' + esc(run.stage || run.phase || '—') + (run.round != null ? ' · 第 ' + esc(run.round) + ' 轮' : '') + '</dd>' +
        '<dt>模式</dt><dd>' + esc(m.mode) + (modeNote ? ' · ' + esc(modeNote) : '') + '</dd>' +
        '<dt>任务</dt><dd>' + esc(run.id || t.backendJobId) + '</dd>' +
        '<dt>更新时间</dt><dd>' + esc(fmt(run.updatedAt || run.startedAt || run.at || '')) + '</dd></dl></div>';
      var evs = Array.isArray(ev) ? ev : (ev && (ev.events || ev.items)) || [];
      html += '<div class="cd-mon-sec"><h3>最近记录（' + evs.length + '）</h3>' + (evs.length ? '<ul class="cd-mon-events">' + evs.slice(-30).reverse().map(function (e) {
        var at = e.at || e.ts || e.time || ''; var who = e.role || e.owner || e.actor || e.source || '';
        var msg = e.text || e.message || e.summary || e.event || e.type || JSON.stringify(e);
        return '<li><div class="ev-top"><span>' + esc(fmt(at)) + '</span>' + (who ? '<span>' + esc(who) + '</span>' : '') + '</div><div class="ev-msg">' + esc(msg) + '</div></li>';
      }).join('') + '</ul>' : '<div class="cd-empty">暂无事件记录。</div>') + '</div>';
      if (v.roles && typeof v.roles === 'object' && !Array.isArray(v.roles)) {
        var keys = Object.keys(v.roles);
        if (keys.length) html += '<div class="cd-mon-sec"><h3>岗位摘要</h3><dl class="cd-mon-kv">' + keys.map(function (k) { var r = v.roles[k] || {}; return '<dt>' + esc(k) + '</dt><dd>' + esc(typeof r === 'string' ? r : (r.status || '—') + (r.count != null ? ' (' + r.count + ')' : '')) + '</dd>'; }).join('') + '</dl></div>';
      }
      html += '<p class="cd-hint">只读视图：来自授权解析服务实时响应，不修改数据。</p>';
    } else {
      html += '<div class="cd-empty">monitor 接口暂无数据。</div>';
    }
    $('monBody').innerHTML = html;
  }
  function exportMonitor() {
    if (!S.mon.data) { toast('暂无可导出的监控数据'); return; }
    var t = taskBy(S.mon.taskCode);
    var snap = { schema: 'capspec.monitor-snapshot.v1', exportedAt: nowIso(), readOnly: true, syntheticData: true, connected: S.conn.ok, apiBase: S.conn.ok ? apiBase() : '', taskCode: t ? t.code : '', backendJobId: t ? (t.backendJobId || '') : '', data: S.mon.data, error: S.mon.error || '' };
    download('capspec-monitor-' + (t ? t.code : 'none') + '.json', JSON.stringify(snap, null, 2));
    toast('已导出只读监控快照');
  }

  /* ---------- 渲染与事件绑定 ---------- */
  function renderDynamic() {
    if (!$('workbench').hidden) {
      if (S.view === 'home') { renderHome(); scheduleListPoll(); }
      if (S.view === 'task') { renderTask(); if (S.conn.ok && S.taskCode) { var t = taskBy(S.taskCode); if (t && t.backendJobId && /解析中|待解析/.test(t.status)) scheduleRefresh(); } }
    }
    if (S.mon.open && !S.mon.data && !S.mon.loading && !S.mon.error) loadMonitor();
  }

  /* ---------- 产品封面：连续向下滚动（真实滚动驱动进度与逐幕显现；支持反向；减少动态效果时静态展示） ---------- */
  var narrScenes = [], narrRaf = 0, reduceMotion = null, revealObs = null;
  function collectScenes() {
    var narr = $('narr'); if (!narr) return;
    var list = Array.prototype.slice.call(narr.querySelectorAll('.cd-scene'));
    if (list.length && (narrScenes.length !== list.length || narrScenes[0] !== list[0])) {
      narrScenes = list;
      if (!(reduceMotion && reduceMotion.matches)) setupReveal();
    }
  }
  function setupReveal() {
    if (!narrScenes.length || !('IntersectionObserver' in window)) return;
    if (revealObs) revealObs.disconnect();
    revealObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        var on = en.isIntersecting;
        en.target.classList.toggle('is-active', on);
        en.target.setAttribute('aria-hidden', on ? 'false' : 'true');
      });
    }, { rootMargin: '-10% 0px -14% 0px', threshold: 0.14 });
    narrScenes.forEach(function (s) { revealObs.observe(s); });
  }
  function applyMotionPreference() {
    var reduced = !!(reduceMotion && reduceMotion.matches);
    if (reduced || !('IntersectionObserver' in window)) {
      if (revealObs) { revealObs.disconnect(); revealObs = null; }
      narrScenes.forEach(function (s) { s.classList.add('is-active'); s.setAttribute('aria-hidden', 'false'); });
      return;
    }
    setupReveal();
  }
  function updateNarrative() {
    var landing = $('view-landing'); if (!landing || landing.hidden) return;
    if (!narrScenes.length) collectScenes();
    var max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    var p = Math.max(0, Math.min(1, window.scrollY / max));
    var bar = $('landingBar'); if (bar) bar.style.transform = 'scaleX(' + p.toFixed(4) + ')';
    narrScenes.forEach(function (s) {
      var r = s.getBoundingClientRect(), vh = window.innerHeight;
      var span = Math.max(1, vh + r.height);
      var sp = Math.max(0, Math.min(1, (vh - r.top) / span));
      s.style.setProperty('--sp', sp.toFixed(4));
    });
  }
  function queueNarrative() {
    if (narrRaf) return;
    narrRaf = requestAnimationFrame(function () { narrRaf = 0; updateNarrative(); });
  }
  function syncHeadVar() {
    var head = $('landingHead'); if (head) document.documentElement.style.setProperty('--head-h', head.offsetHeight + 'px');
  }
  var scrollSaveT = 0;
  function rememberLandingScroll() {
    var landing = $('view-landing');
    if (!landing || landing.hidden) return;
    clearTimeout(scrollSaveT);
    scrollSaveT = setTimeout(function () {
      save(LS_SCROLL, { y: Math.round(window.scrollY), at: Date.now() });
    }, 220);
  }
  function restoreLandingScroll() {
    var landing = $('view-landing');
    if (!landing || landing.hidden) return;
    var rec = load(LS_SCROLL, null);
    if (!rec || typeof rec.y !== 'number' || Date.now() - (rec.at || 0) > 15000) return;
    var max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
    var y = Math.max(0, Math.min(max, rec.y));
    if (y <= 0) return;
    window.scrollTo(0, y);
    queueNarrative();
    setTimeout(function () { window.scrollTo(0, y); collectScenes(); queueNarrative(); }, 80);
  }
  function bindNarrative() {
    document.documentElement.classList.add('cd-js');
    if (window.matchMedia) {
      reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
      var onMotionChange = function () { applyMotionPreference(); queueNarrative(); };
      if (reduceMotion.addEventListener) reduceMotion.addEventListener('change', onMotionChange);
      else if (reduceMotion.addListener) reduceMotion.addListener(onMotionChange);
    }
    collectScenes();
    applyMotionPreference();
    window.addEventListener('scroll', function () { queueNarrative(); rememberLandingScroll(); }, { passive: true });
    window.addEventListener('resize', function () { syncHeadVar(); queueNarrative(); });
    window.addEventListener('load', queueNarrative);
    syncHeadVar();
    queueNarrative();
    restoreLandingScroll();
    setTimeout(function () { syncHeadVar(); queueNarrative(); }, 60);
  }

  function bind() {
    $('enterBtn').addEventListener('click', function () { enterWorkbench('home'); });
    if ($('enterBtn2')) $('enterBtn2').addEventListener('click', function () { enterWorkbench('home'); });
    $('landingSettings').addEventListener('click', function () { enterWorkbench('settings'); });
    $('brandBtn').addEventListener('click', showLanding);
    $('connPill').addEventListener('click', function () { setView('settings'); });
    document.querySelectorAll('.cd-nav button[data-view]').forEach(function (b) {
      b.addEventListener('click', function () {
        var v = b.getAttribute('data-view');
        if (v === 'home') { S.taskCode = ''; if (location.hash) history.replaceState(null, '', location.pathname + location.search); }
        setView(v);
      });
    });
    $('taskForm').addEventListener('submit', onSubmit);
    $('taskFile').addEventListener('change', function () {
      var f = $('taskFile').files[0];
      $('uploadHint').textContent = f ? (f.name + ' · ' + f.size + ' B · ' + (S.conn.ok && apiBase() ? '已连接：提交后自动解析' : '未连接：仅登记元数据与 SHA-256，原稿不上传')) : '未连接解析服务时仅登记任务，不解析、不显示假进度。';
    });
    $('taskSearch').addEventListener('input', renderHome);
    $('taskBack').addEventListener('click', goHome);
    $('setSave').addEventListener('click', saveSettings);
    $('setClear').addEventListener('click', clearSettings);
    $('hoTask').addEventListener('change', function () { S.hoSelected = $('hoTask').value; $('hoMsg').textContent = ''; renderHandoff(); });
    $('hoFile').addEventListener('change', function () {
      var f = $('hoFile').files[0]; if (!f) return;
      var rd = new FileReader(); rd.onload = function () { $('hoRaw').value = String(rd.result || ''); $('hoMsg').textContent = '已读入 ' + f.name + '，点击“入档”保存原文'; }; rd.readAsText(f); $('hoFile').value = '';
    });
    $('hoExport').addEventListener('click', exportHandoff);
    $('hoImport').addEventListener('click', function () { importHandoff($('hoKind').value, $('hoRaw').value); });
    $('monTask').addEventListener('change', function () { S.mon.taskCode = $('monTask').value; loadMonitor(); });
    $('monRefresh').addEventListener('click', loadMonitor);
    $('monExport').addEventListener('click', exportMonitor);
    document.addEventListener('click', function (e) {
      var el = e.target.closest('[data-monitor]'); if (el) { if (el.getAttribute('data-monitor') === 'open') openMonitor(); else closeMonitor(); return; }
      var h = e.target.closest('[data-handoff]'); if (h && h.getAttribute('data-handoff') === 'close') closeHandoff();
    });
    // 任务链接：自托管（非嵌入）环境由 <a href> 在当前窗口直接跳转；LangHub 以沙箱 iframe 嵌入且把子框架跳转拦截为 CSP frame-src 错误页，因此嵌入且平台提供 openExternal 时拦截点击，直接调用平台桥打开完整复核台。
    document.addEventListener('click', function (e) {
      var a = e.target && e.target.closest ? e.target.closest('a.tr-main[href], a#actOpen[href]') : null;
      if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || a.target === '_blank') return;
      var href = a.href; if (!href) return;
      if (href.split('#')[0] === location.href.split('#')[0]) return;
      var nav = window.NoumiBridge && window.NoumiBridge.navigation;
      if (!nav || typeof nav.openExternal !== 'function') return;
      var embedded = false;
      try { embedded = window.self !== window.top; } catch (err) { embedded = true; }
      if (!embedded) return;
      e.preventDefault();
      try {
        var r = nav.openExternal(href);
        if (r && typeof r.catch === 'function') r.catch(function (err) {
          var msg = String((err && (err.code || err.message)) || err || '');
          if (msg.indexOf('NOUMI_BROWSER_CANCELLED') >= 0) toast('已取消打开完整复核台');
          else toast('未能打开完整复核台，请检查平台外部链接权限');
        });
      } catch (err) { toast('未能打开完整复核台'); }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      if (S.mon.open) closeMonitor();
      else if (!$('handoffRoot').hidden) closeHandoff();
    });
  }
  function boot() {
    bind();
    bindNarrative();
    $('view-landing').hidden = false; $('workbench').hidden = true;
    var m = /^#task=([^&]+)/.exec(location.hash || '');
    if (m) {
      var code = decodeURIComponent(m[1]);
      if (taskBy(code)) { S.entered = true; $('view-landing').hidden = true; $('workbench').hidden = false; openTask(code); }
      else { history.replaceState(null, '', location.pathname + location.search); }
    }
    var params = new URLSearchParams(location.search || '');
    if (!m && (params.get('view') === 'workbench' || /^#workbench$/i.test(location.hash || ''))) {
      var rj = params.get('returnJob') || '';
      history.replaceState(null, '', location.pathname);
      enterWorkbench('home');
      // 复核台「返回工作台」携带 returnJob：回到原任务详情（保留该任务的链接与操作入口）。
      if (rj) {
        var rt = S.tasks.find(function (t) { return t.backendJobId === rj || t.code === rj; });
        if (rt) openTask(rt.code);
      }
    }
    probe(false);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
