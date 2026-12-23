/* 行业知识库框架 · 前端逻辑（无外部依赖） */
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const esc = (s) => String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));

  let state = null;
  let index = { packs: [], groups: [], count: 0 };
  let kb = null;
  let currentSceneId = null;
  let roleFilter = '';
  let sceneSearch = '';
  let sceneTab = 'sop';
  let groupFilter = '全部';
  let packSearch = '';

  async function api(path, opts) {
    const res = await fetch(path, opts || {});
    let data = {};
    try { data = await res.json(); } catch (e) { data = {}; }
    if (!res.ok) {
      const err = new Error(data.error || ('请求失败：' + res.status));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function postJSON(path, body) {
    return api(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
  }

  function toast(msg, kind) {
    const el = $('#toast');
    el.textContent = msg;
    el.className = 'show ' + (kind || '');
    clearTimeout(el._t);
    el._t = setTimeout(() => { el.className = ''; }, 3200);
  }

  // ---------------------------------------------------------------------
  // 极简 Markdown 渲染（标题 / 列表 / 表格 / 代码块 / 粗体 / 行内代码）
  // ---------------------------------------------------------------------
  function mdToHtml(md) {
    if (!md) return '<p class="muted">（无内容）</p>';
    const lines = String(md).replace(/\r\n/g, '\n').split('\n');
    const inline = (t) => esc(t)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    let html = '';
    let i = 0;
    let inCode = false;
    let codeBuf = [];
    while (i < lines.length) {
      const line = lines[i];
      if (line.trim().startsWith('```')) {
        if (!inCode) { inCode = true; codeBuf = []; }
        else { inCode = false; html += '<pre class="code">' + esc(codeBuf.join('\n')) + '</pre>'; }
        i++; continue;
      }
      if (inCode) { codeBuf.push(line); i++; continue; }
      if (/^\s*$/.test(line)) { i++; continue; }

      const h = line.match(/^(#{1,6})\s+(.*)$/);
      if (h) {
        const lvl = Math.min(6, h[1].length + 1);
        html += '<h' + lvl + '>' + inline(h[2]) + '</h' + lvl + '>';
        i++; continue;
      }

      // 表格
      if (line.trim().startsWith('|') && i + 1 < lines.length && /^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$/.test(lines[i + 1])) {
        const parseRow = (r) => r.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
        const headers = parseRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim().startsWith('|')) { rows.push(parseRow(lines[i])); i++; }
        html += '<div class="table-wrap"><table><thead><tr>' + headers.map((x) => '<th>' + inline(x) + '</th>').join('') +
          '</tr></thead><tbody>' + rows.map((r) => '<tr>' + r.map((c) => '<td>' + inline(c) + '</td>').join('') + '</tr>').join('') +
          '</tbody></table></div>';
        continue;
      }

      // 列表
      if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
        const ordered = /^\s*\d+\.\s+/.test(line);
        const items = [];
        while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, ''));
          i++;
        }
        const tag = ordered ? 'ol' : 'ul';
        html += '<' + tag + '>' + items.map((x) => '<li>' + inline(x) + '</li>').join('') + '</' + tag + '>';
        continue;
      }

      // 段落
      const para = [line];
      i++;
      while (i < lines.length && lines[i].trim() &&
        !/^(#{1,6}\s|\s*([-*]|\d+\.)\s+|\s*\|)/.test(lines[i]) && !lines[i].trim().startsWith('```')) {
        para.push(lines[i]); i++;
      }
      html += '<p>' + inline(para.join(' ')) + '</p>';
    }
    if (inCode) html += '<pre class="code">' + esc(codeBuf.join('\n')) + '</pre>';
    return html;
  }

  // ---------------------------------------------------------------------
  // 顶栏
  // ---------------------------------------------------------------------
  function renderTop() {
    const st = $('#top-status');
    const ac = $('#top-actions');
    if (!state) { st.innerHTML = ''; ac.innerHTML = ''; return; }
    let chip = '<span class="status-chip">○ 未选择行业</span>';
    if (state.status === 'locked') chip = '<span class="status-chip locked">● 已锁定：' + esc(state.industry ? state.industry.name : '') + '</span>';
    else if (state.status === 'choosing') chip = '<span class="status-chip choosing">● 已授权，待选择</span>';
    else if (state.status === 'tampered') chip = '<span class="status-chip error">● 状态异常</span>';
    st.innerHTML = chip;
    ac.innerHTML = state.status === 'locked'
      ? '<button class="btn" id="btn-change">变更行业（需授权码）</button>'
      : '';
    const b = $('#btn-change');
    if (b) b.onclick = openChangeModal;
  }

  // ---------------------------------------------------------------------
  // 选择页
  // ---------------------------------------------------------------------
  function renderSelection() {
    const choosing = state.status === 'choosing';
    const totalScenes = index.packs.reduce((a, p) => a + (p.sceneCount || 0), 0);
    $('#app').innerHTML =
      '<section class="hero">' +
        '<h1>' + (choosing ? '管理员授权已通过，请选择新的行业' : '选择你的行业，锁定专属知识库') + '</h1>' +
        '<p>从 ' + index.count + ' 个行业场景库中任选一个。锁定后，这个框架只展示该行业的知识；再次变更需要管理员签发授权码。</p>' +
        '<div class="hero-stats">' +
          '<div><b>' + index.count + '</b><span>行业场景库</span></div>' +
          '<div><b>' + totalScenes + '</b><span>场景</span></div>' +
          '<div><b>' + index.groups.length + '</b><span>行业大类</span></div>' +
        '</div>' +
        (choosing
          ? '<div class="notice ok">授权有效期至 ' + new Date(state.unlockExpires * 1000).toLocaleString() + '，请尽快完成选择。</div>'
          : '<div class="notice warn">锁定后不能自行更改；如需变更，需要管理员签发授权码。请确认你选择的是自己所在（或服务）的行业。</div>') +
      '</section>' +
      '<section class="filters">' +
        '<div class="group-tabs" id="group-tabs"></div>' +
        '<input id="pack-search" class="search" placeholder="搜索行业名称或场景…" value="' + esc(packSearch) + '">' +
      '</section>' +
      '<section class="grid" id="pack-grid"></section>';

    renderGroupTabs();
    renderPackGrid();
    const ps = $('#pack-search');
    ps.oninput = function () { packSearch = ps.value; renderPackGrid(); };
  }

  function renderGroupTabs() {
    const el = $('#group-tabs');
    if (!el) return;
    const groups = ['全部'].concat(index.groups || []);
    el.innerHTML = groups.map((g) =>
      '<button class="group-tab' + (groupFilter === g ? ' active' : '') + '" data-group="' + esc(g) + '">' + esc(g) + '</button>'
    ).join('');
    el.querySelectorAll('.group-tab').forEach((b) => {
      b.onclick = function () { groupFilter = b.dataset.group; renderGroupTabs(); renderPackGrid(); };
    });
  }

  function renderPackGrid() {
    const el = $('#pack-grid');
    if (!el) return;
    const q = packSearch.trim().toLowerCase();
    const list = index.packs.filter((p) => {
      if (groupFilter !== '全部' && p.group !== groupFilter) return false;
      if (!q) return true;
      const hay = [p.name, p.group, (p.roles || []).join(' '), (p.topScenes || []).join(' ')].join(' ').toLowerCase();
      return hay.indexOf(q) >= 0;
    });
    if (!list.length) {
      el.innerHTML = '<div class="empty-state">没有匹配的行业库，换个关键词试试。</div>';
      return;
    }
    el.innerHTML = list.map((p) =>
      '<article class="pack-card">' +
        '<div class="pack-group">' + esc(p.group) + '</div>' +
        '<h3>' + esc(p.name) + '</h3>' +
        '<div class="pack-meta">' + p.sceneCount + ' 个场景 · ' + (p.roles || []).length + ' 个角色' + (p.signed ? ' · 已签名' : '') + '</div>' +
        '<ul class="pack-scenes">' + (p.topScenes || []).map((t) => '<li>' + esc(t) + '</li>').join('') + '</ul>' +
        '<div class="pack-roles">' + (p.roles || []).slice(0, 4).map((r) => '<span class="tag">' + esc(r) + '</span>').join('') +
          ((p.roles || []).length > 4 ? '<span class="more">…</span>' : '') + '</div>' +
        '<button class="btn primary" data-pack="' + esc(p.id) + '">选择并锁定</button>' +
      '</article>'
    ).join('');
    el.querySelectorAll('[data-pack]').forEach((b) => {
      b.onclick = function () {
        const pack = index.packs.find((p) => p.id === b.dataset.pack);
        if (pack) confirmLock(pack);
      };
    });
  }

  // ---------------------------------------------------------------------
  // 弹窗
  // ---------------------------------------------------------------------
  function openModal(html, onMount) {
    const root = $('#modal-root');
    root.innerHTML = '<div class="modal-backdrop"><div class="modal">' + html + '</div></div>';
    root.querySelectorAll('[data-act="cancel"]').forEach((b) => { b.onclick = closeModal; });
    const back = root.querySelector('.modal-backdrop');
    back.addEventListener('click', function (e) { if (e.target === back) closeModal(); });
    if (onMount) onMount(root);
  }

  function closeModal() { $('#modal-root').innerHTML = ''; }

  function confirmLock(pack) {
    openModal(
      '<h2>确认锁定「' + esc(pack.name) + '」？</h2>' +
      '<p class="muted">行业大类：' + esc(pack.group) + ' · ' + pack.sceneCount + ' 个场景 · ' + (pack.roles || []).length + ' 个角色</p>' +
      '<div class="notice warn">锁定后本机只能查看该行业的知识库。变更行业需要管理员授权码（绑定本机指纹与有效期）。</div>' +
      '<p class="muted">本机指纹：<code>' + esc(state.machineShort) + '…</code></p>' +
      '<div class="modal-actions"><button class="btn" data-act="cancel">取消</button><button class="btn primary" id="confirm-lock">确认锁定</button></div>',
      function (root) {
        root.querySelector('#confirm-lock').onclick = async function () {
          try {
            const res = await postJSON('/api/select', { industry: pack.id });
            state = res;
            kb = null;
            currentSceneId = null;
            roleFilter = '';
            sceneSearch = '';
            closeModal();
            toast('已锁定：' + pack.name, 'ok');
            renderTop();
            await loadKB();
          } catch (e) {
            closeModal();
            toast(e.message || '锁定失败', 'error');
            state = await api('/api/state');
            renderTop();
            renderMain();
          }
        };
      }
    );
  }

  // ---------------------------------------------------------------------
  // 知识库页
  // ---------------------------------------------------------------------
  async function loadKB() {
    kb = await api('/api/kb');
    const wanted = new URLSearchParams(window.location.search).get('scene');
    if (wanted && (kb.scenes || []).some((s) => s.id === wanted)) currentSceneId = wanted;
    renderMain();
  }

  function renderMain() {
    const app = $('#app');
    if (!state) return;
    if (state.status === 'tampered') { renderRecovery(); return; }
    if (state.status === 'locked') {
      if (!kb) {
        app.innerHTML = '<div class="loading">正在加载知识库…</div>';
        loadKB().catch((e) => {
          app.innerHTML = '<div class="error-box">' + esc(e.message) + '</div>';
        });
        return;
      }
      renderKB();
    } else {
      renderSelection();
    }
  }

  function renderKB() {
    const m = kb.manifest;
    $('#app').innerHTML =
      '<div class="kb">' +
        '<aside class="kb-side">' +
          '<div class="kb-head">' +
            '<div class="kb-group">' + esc(m.group) + '</div>' +
            '<div class="kb-name">' + esc(m.name) + '</div>' +
            '<div class="kb-meta">' + m.sceneCount + ' 个场景 · 已锁定' + (m.signed ? ' · 已签名' : '') + '</div>' +
          '</div>' +
          '<input id="scene-search" class="search" placeholder="搜索场景 / SOP / 输出" value="' + esc(sceneSearch) + '">' +
          '<div class="role-list" id="role-list"></div>' +
          '<div class="scene-list" id="scene-list"></div>' +
        '</aside>' +
        '<section class="kb-main" id="scene-panel"></section>' +
      '</div>';
    const si = $('#scene-search');
    si.oninput = function () { sceneSearch = si.value; renderSceneList(); };
    renderRoleList();
    renderSceneList();
    renderScenePanel();
  }

  function renderRoleList() {
    const el = $('#role-list');
    if (!el) return;
    const roles = kb.manifest.roles || [];
    el.innerHTML = '<button class="role-chip' + (roleFilter === '' ? ' active' : '') + '" data-role="">全部</button>' +
      roles.map((r) => '<button class="role-chip' + (roleFilter === r ? ' active' : '') + '" data-role="' + esc(r) + '">' + esc(r) + '</button>').join('');
    el.querySelectorAll('.role-chip').forEach((b) => {
      b.onclick = function () { roleFilter = b.dataset.role; renderRoleList(); renderSceneList(); };
    });
  }

  function filteredScenes() {
    const q = sceneSearch.trim().toLowerCase();
    return (kb.scenes || []).filter((s) => {
      if (roleFilter && s.role !== roleFilter) return false;
      if (!q) return true;
      const hay = [s.id, s.title, s.role, s.hook, s.summary, (s.tags || []).join(' '), s.sop, s.prompt, s.outputs].join(' ').toLowerCase();
      return hay.indexOf(q) >= 0;
    });
  }

  function renderSceneList() {
    const el = $('#scene-list');
    if (!el) return;
    const list = filteredScenes();
    if (!list.length) {
      el.innerHTML = '<div class="empty-state small">没有匹配的场景</div>';
      return;
    }
    el.innerHTML = list.map((s) =>
      '<button class="scene-item' + (s.id === currentSceneId ? ' active' : '') + '" data-scene="' + esc(s.id) + '">' +
        '<div class="scene-item-top"><span class="sid">' + esc(s.id) + '</span>' + (s.tier ? '<span class="tier-tag">' + esc(s.tier) + '</span>' : '') + '</div>' +
        '<div class="scene-item-title">' + esc(s.title) + '</div>' +
        '<div class="scene-item-role">' + esc(s.role || '通用') + '</div>' +
      '</button>'
    ).join('');
    el.querySelectorAll('[data-scene]').forEach((b) => {
      b.onclick = function () {
        currentSceneId = b.dataset.scene;
        sceneTab = 'sop';
        renderSceneList();
        renderScenePanel();
      };
    });
  }

  function sceneToolUrl(s) {
    if (!s.tool) return null;
    return kb.packBase + s.tool.split('/').map(encodeURIComponent).join('/');
  }

  function renderScenePanel() {
    const el = $('#scene-panel');
    if (!el) return;
    const s = (kb.scenes || []).find((x) => x.id === currentSceneId);
    if (!s) {
      const m = kb.manifest;
      el.innerHTML =
        '<div class="overview">' +
          '<div class="overview-top">' +
            '<div><h2>' + esc(m.name) + '</h2>' +
            '<p class="muted">' + esc(m.group) + ' · ' + m.sceneCount + ' 个场景 · ' + (m.roles || []).length + ' 个角色 · 锁定于 ' + esc((state.selectedAt || '').replace('T', ' ').slice(0, 16)) + '</p></div>' +
            (kb.workbench ? '<a class="btn primary" target="_blank" rel="noopener" href="' + esc(kb.workbench) + '">打开工作台</a>' : '') +
          '</div>' +
          '<div class="notice">从左侧选择一个场景，查看它的 SOP、Prompt、预期输出与工具。</div>' +
          '<div class="role-grid">' +
            (m.roles || []).map((r) => {
              const n = (kb.scenes || []).filter((x) => x.role === r).length;
              return '<div class="role-card"><b>' + esc(r) + '</b><span>' + n + ' 个场景</span></div>';
            }).join('') +
          '</div>' +
        '</div>';
      return;
    }
    const tabs = [['sop', 'SOP'], ['prompt', 'Prompt'], ['outputs', '预期输出'], ['data', '工具与数据'], ['card', '场景卡']];
    el.innerHTML =
      '<div class="scene-head">' +
        '<div class="scene-topline"><span class="scene-id">' + esc(s.id) + '</span>' +
          (s.tier ? '<span class="chip tier">' + esc(s.tier) + '</span>' : '') +
          '<span class="chip">' + esc(s.role || '通用') + '</span></div>' +
        '<h2>' + esc(s.title) + '</h2>' +
        (s.hook ? '<p class="hook">' + esc(s.hook) + '</p>' : '') +
        (s.summary ? '<p class="muted">' + esc(s.summary) + '</p>' : '') +
        ((s.tags || []).length ? '<div class="tags">' + s.tags.map((t) => '<span class="tag">' + esc(t) + '</span>').join('') + '</div>' : '') +
      '</div>' +
      '<div class="tabs">' + tabs.map(([k, label]) =>
        '<button class="tab' + (sceneTab === k ? ' active' : '') + '" data-tab="' + k + '">' + label + '</button>'
      ).join('') + '</div>' +
      '<div class="tab-body" id="tab-body"></div>';
    el.querySelectorAll('.tab').forEach((b) => {
      b.onclick = function () { sceneTab = b.dataset.tab; renderScenePanel(); };
    });
    const body = $('#tab-body');
    if (sceneTab === 'sop') {
      body.innerHTML = '<div class="md">' + mdToHtml(s.sop) + '</div>';
    } else if (sceneTab === 'prompt') {
      body.innerHTML = s.prompt
        ? '<pre class="code">' + esc(s.prompt) + '</pre>'
        : '<p class="muted">（该场景没有独立 Prompt）</p>';
    } else if (sceneTab === 'outputs') {
      body.innerHTML = '<div class="md">' + mdToHtml(s.outputs) + '</div>';
    } else if (sceneTab === 'data') {
      const toolUrl = sceneToolUrl(s);
      body.innerHTML =
        (toolUrl ? '<p><a class="btn primary" target="_blank" rel="noopener" href="' + esc(toolUrl) + '">打开工具页</a></p>' : '<p class="muted">该场景没有独立工具页。</p>') +
        (s.sampleData ? '<h4>样例数据</h4><pre class="code">' + esc(JSON.stringify(s.sampleData, null, 2)) + '</pre>' : '') +
        (s.sourceUrl ? '<p class="muted">来源：' + esc(s.sourceUrl) + '</p>' : '');
    } else {
      body.innerHTML = '<pre class="code">' + esc(JSON.stringify(s.card || {}, null, 2)) + '</pre>';
    }
  }

  // ---------------------------------------------------------------------
  // 变更行业弹窗
  // ---------------------------------------------------------------------
  function openChangeModal() {
    if (!state || state.status !== 'locked') return;
    const groups = index.groups || [];
    const options = groups.map((g) =>
      '<optgroup label="' + esc(g) + '">' +
        index.packs.filter((p) => p.group === g).map((p) =>
          '<option value="' + esc(p.id) + '">' + esc(p.name) + '（' + p.sceneCount + ' 场景）</option>'
        ).join('') +
      '</optgroup>'
    ).join('');
    openModal(
      '<h2>变更行业</h2>' +
      '<p class="muted">当前行业：<b>' + esc(state.industry ? state.industry.name : '') + '</b> · 本机指纹：<code>' + esc(state.machineShort) + '…</code></p>' +
      '<div class="form-row"><label>目标行业</label><select id="change-target">' + options + '</select></div>' +
      '<div class="form-row"><button class="btn" id="gen-request">生成申请码</button></div>' +
      '<div id="request-box" class="hidden form-row">' +
        '<label>申请码（复制后发给管理员）</label>' +
        '<textarea id="request-code" readonly></textarea>' +
        '<button class="btn small" id="copy-request">复制申请码</button>' +
      '</div>' +
      '<div class="form-row"><label>管理员授权码</label>' +
        '<textarea id="auth-code" placeholder="粘贴管理员发回的 IKF1… 授权码"></textarea></div>' +
      '<div class="modal-actions"><button class="btn" data-act="cancel">取消</button>' +
        '<button class="btn primary" id="do-unlock">验证并切换</button></div>',
      function (root) {
        root.querySelector('#gen-request').onclick = async function () {
          try {
            const to = root.querySelector('#change-target').value;
            const res = await postJSON('/api/request-change', { to: to });
            root.querySelector('#request-box').classList.remove('hidden');
            root.querySelector('#request-code').value = res.requestCode;
            toast('申请码已生成，请发给管理员', 'ok');
          } catch (e) { toast(e.message, 'error'); }
        };
        root.querySelector('#copy-request').onclick = function () {
          const ta = root.querySelector('#request-code');
          ta.select();
          navigator.clipboard ? navigator.clipboard.writeText(ta.value).then(() => toast('已复制', 'ok')) : document.execCommand('copy');
        };
        root.querySelector('#do-unlock').onclick = async function () {
          try {
            const code = root.querySelector('#auth-code').value.trim();
            const res = await postJSON('/api/unlock', { code: code });
            state = res.state;
            closeModal();
            toast(res.message || '授权通过', 'ok');
            kb = null;
            currentSceneId = null;
            renderTop();
            if (state.status === 'locked') { await loadKB(); } else { renderMain(); }
          } catch (e) { toast(e.message, 'error'); }
        };
      }
    );
  }

  // ---------------------------------------------------------------------
  // 状态异常恢复
  // ---------------------------------------------------------------------
  function renderRecovery() {
    $('#app').innerHTML =
      '<section class="hero">' +
        '<h1>锁定状态异常</h1>' +
        '<p>' + esc(state.error || '状态校验失败') + '</p>' +
        '<p>请生成恢复申请码发给管理员，管理员签发授权码后在此输入。</p>' +
        '<p class="muted">本机指纹：<code>' + esc(state.machineShort) + '…</code></p>' +
        '<div class="recovery-actions"><button class="btn" id="gen-recovery">生成恢复申请码</button></div>' +
        '<div id="recovery-box" class="hidden"><textarea id="recovery-code" readonly></textarea>' +
          '<button class="btn small" id="copy-recovery">复制</button></div>' +
        '<div class="form-row"><label>管理员授权码</label>' +
          '<textarea id="recovery-auth" placeholder="粘贴 IKF1… 授权码"></textarea></div>' +
        '<button class="btn primary" id="do-recovery">验证并恢复</button>' +
      '</section>';
    $('#gen-recovery').onclick = async function () {
      try {
        const res = await postJSON('/api/request-change', { to: '*', note: 'state recovery' });
        const box = $('#recovery-box');
        box.classList.remove('hidden');
        $('#recovery-code').value = res.requestCode;
      } catch (e) { toast(e.message, 'error'); }
    };
    $('#copy-recovery').onclick = function () {
      const ta = $('#recovery-code'); ta.select();
      navigator.clipboard ? navigator.clipboard.writeText(ta.value).then(() => toast('已复制', 'ok')) : document.execCommand('copy');
    };
    $('#do-recovery').onclick = async function () {
      try {
        const res = await postJSON('/api/unlock', { code: $('#recovery-auth').value.trim() });
        state = res.state;
        kb = null;
        toast('已恢复', 'ok');
        renderTop();
        renderMain();
      } catch (e) { toast(e.message, 'error'); }
    };
  }

  // ---------------------------------------------------------------------
  // 启动
  // ---------------------------------------------------------------------
  async function init() {
    try {
      const [idx, st] = await Promise.all([api('/api/industries'), api('/api/state')]);
      index = idx;
      state = st;
    } catch (e) {
      $('#app').innerHTML = '<div class="error-box">加载失败：' + esc(e.message) + '</div>';
      return;
    }
    renderTop();
    renderMain();
  }

  init();
})();
