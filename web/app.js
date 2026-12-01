/* 品牌内容创作 Agent —— 前端逻辑（零依赖，原生 JS）
   与 server.py 的 JSON API 对接：/api/health /api/generate /api/review
   /api/calendar /api/history /api/brand_kit /api/config */
(() => {
  'use strict';

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));
  const PLATFORM_COLOR = {
    小红书: 'var(--xhs)',
    公众号: 'var(--gzh)',
    抖音: 'var(--dy)',
    微博: 'var(--wb)',
  };
  const SAMPLE_BRIEF =
    '轻甜 0 糖奶茶新品上市，主打 0 蔗糖、冷萃茶底，目标人群是怕胖又爱喝奶茶的年轻人，' +
    '首发期买二赠杯套，希望在小红书和抖音上先种草。';

  const state = {
    items: [],
    active: 0,
    calendar: null,
    health: null,
    busy: 0,
  };

  /* ---------- 小工具 ---------- */

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }

  function chars(text) {
    return Array.from(String(text || '')).length;
  }

  function toast(message, ms = 2800) {
    const el = $('#toast');
    el.textContent = message;
    el.hidden = false;
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => { el.hidden = true; }, ms);
  }

  function download(name, text, type = 'text/plain;charset=utf-8') {
    const blob = new Blob([text], { type });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function formatTime(iso) {
    if (!iso) return '';
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return iso;
    const pad = (n) => String(n).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} `
      + `${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  async function copyText(text, message) {
    try {
      await navigator.clipboard.writeText(text);
      toast(message || '已复制');
    } catch {
      toast('复制失败，请手动选中复制');
    }
  }

  async function api(path, options = {}) {
    state.busy += 1;
    $('#progress').hidden = false;
    try {
      const init = { method: options.method || 'GET', headers: { 'Content-Type': 'application/json' } };
      if (options.body !== undefined) init.body = JSON.stringify(options.body);
      const response = await fetch(path, init);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `请求失败（${response.status}）`);
      return data;
    } finally {
      state.busy -= 1;
      if (state.busy <= 0) {
        state.busy = 0;
        $('#progress').hidden = true;
      }
    }
  }

  /* ---------- 视图 ---------- */

  function switchView(name) {
    $$('.view-tab').forEach((tab) => {
      const on = tab.dataset.view === name;
      tab.classList.toggle('is-active', on);
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $$('.view').forEach((view) => view.classList.remove('is-active'));
    const view = $('#view-' + name);
    if (view) view.classList.add('is-active');
    if (name === 'history') loadHistory();
  }

  /* ---------- 渲染：规划 ---------- */

  function renderPlan(plan) {
    plan = plan || {};
    const angles = Array.isArray(plan.angles) ? plan.angles : [];
    const pick = plan.recommended || '';
    const parts = [];
    if (plan.audience) parts.push(`<dl><dt>目标人群</dt><dd>${esc(plan.audience)}</dd></dl>`);
    if (plan.insight) parts.push(`<dl><dt>核心洞察</dt><dd>${esc(plan.insight)}</dd></dl>`);
    if (angles.length) {
      const html = angles.map((angle) => (
        `<div class="angle${angle.name === pick ? ' is-pick' : ''}">`
        + `<b>${esc(angle.name)}</b><span>${esc(angle.hook)}</span><em>${esc(angle.why)}</em></div>`
      )).join('');
      parts.push(`<dl><dt>三个内容角度${pick ? '（已推荐）' : ''}</dt><dd>${html}</dd></dl>`);
    }
    if (plan.reason) parts.push(`<dl><dt>推荐理由</dt><dd>${esc(plan.reason)}</dd></dl>`);
    if (plan.publish_tip) parts.push(`<dl><dt>发布建议</dt><dd>${esc(plan.publish_tip)}</dd></dl>`);
    const avoid = Array.isArray(plan.avoid) ? plan.avoid.filter(Boolean) : [];
    if (avoid.length) {
      parts.push(`<dl><dt>表达禁区</dt><dd><ul>${avoid.map((item) => `<li>${esc(item)}</li>`).join('')}</ul></dd></dl>`);
    }
    $('#plan').innerHTML = parts.join('') || '<p class="hint">没有规划数据</p>';
  }

  /* ---------- 渲染：批注 ---------- */

  function annotatedHtml(text, annotations) {
    const chars = Array.from(String(text || ''));
    const list = (Array.isArray(annotations) ? annotations : [])
      .filter((a) => Number.isInteger(a.start) && Number.isInteger(a.end) && a.end > a.start)
      .sort((a, b) => a.start - b.start || a.end - b.end);
    let html = '';
    let pos = 0;
    for (const item of list) {
      if (item.start < pos) continue; // 重叠批注只保留先出现的一条
      html += esc(chars.slice(pos, item.start).join(''));
      const cls = item.severity === 'low' ? 'pen low' : 'pen';
      html += `<mark class="${cls}" title="${esc(item.type || '')}">`
        + `${esc(chars.slice(item.start, item.end).join(''))}</mark>`;
      pos = item.end;
    }
    return html + esc(chars.slice(pos).join(''));
  }

  /* ---------- 渲染：单条结果 ---------- */

  function updateCount() {
    const text = $('#draft').innerText || '';
    $('#draft-count').textContent = `${chars(text.replace(/\s/g, ''))} 字`;
  }

  function renderItem(item) {
    const review = item.review || {};
    const rules = review.rules || {};
    const finalRules = review.final_rules || {};
    const passed = Boolean(finalRules.passed);

    renderPlan(item.plan);

    const draftEl = $('#draft');
    draftEl.textContent = item.draft_text || '';
    draftEl.classList.remove('is-dirty');
    $('#draft-platform').textContent = item.platform || '';
    updateCount();

    $('#proof-text').innerHTML = annotatedHtml(
      review.draft_text || item.draft_text || '',
      rules.annotations || [],
    );

    const issues = Array.isArray(rules.issues) ? rules.issues : [];
    const notesEl = $('#proof-notes');
    notesEl.className = 'notes' + (issues.length ? '' : ' is-clean');
    notesEl.innerHTML = issues.length
      ? issues.map((issue) => (
        `<li><b>${esc(issue.type)}${issue.term ? '：' + esc(issue.term) : ''}</b>`
        + `<span>${esc(issue.fix || '')}</span></li>`
      )).join('')
      : '<li><b>规则全部通过</b><span>发布前请人工再读一遍事实和语气</span></li>';

    const score = finalRules.score ?? rules.score ?? '–';
    $('#score').textContent = score;

    const stamp = $('#stamp');
    stamp.hidden = false;
    stamp.textContent = passed ? '通 过' : '待 修';
    stamp.classList.toggle('is-bad', !passed);
    $('#proof-note').textContent = passed ? '终稿通过规则检查' : `终稿仍有 ${issues.length} 处问题`;

    const llm = review.llm;
    let note;
    if (review.error) note = `模型审核失败：${review.error}（已保留初稿）`;
    else if (llm) note = `初稿规则分 ${rules.score ?? '–'} · 模型判定「${llm.verdict === 'pass' ? '通过' : '需修改'}」${llm.notes ? '：' + llm.notes : ''}`;
    else note = `演示模式 · 初稿规则分 ${rules.score ?? '–'}`;
    if (review.meta) note += '';
    $('#llm-notes').textContent = note;

    $('#final-text').textContent = review.final_text || '';
    const finalSheet = document.querySelector('.final-sheet');
    if (finalSheet) finalSheet.classList.toggle('is-bad', !passed);

    $('#stage-empty').hidden = true;
    $('#stage-list').hidden = false;
  }

  /* ---------- 渲染：平台标签 ---------- */

  function renderTabs() {
    const tabs = $('#result-tabs');
    if (state.items.length <= 1) {
      tabs.hidden = true;
      tabs.innerHTML = '';
      return;
    }
    tabs.hidden = false;
    tabs.innerHTML = state.items.map((item, index) => {
      const color = PLATFORM_COLOR[item.platform] || 'var(--ink-3)';
      const bad = !(item.review && item.review.final_rules && item.review.final_rules.passed);
      return `<button class="rtab${index === state.active ? ' is-active' : ''}" `
        + `data-index="${index}" role="tab" style="--c:${color}">`
        + `<i></i>${esc(item.platform)}<span class="dot${bad ? ' is-bad' : ''}"></span></button>`;
    }).join('');
    tabs.querySelectorAll('.rtab').forEach((button) => {
      button.addEventListener('click', () => {
        state.active = Number(button.dataset.index);
        renderTabs();
        renderItem(state.items[state.active]);
      });
    });
  }

  /* ---------- 渲染：日历 ---------- */

  function renderCalendar(calendar) {
    state.calendar = calendar;
    const el = $('#cal-result');
    if (!calendar || !Array.isArray(calendar.slots) || !calendar.slots.length) {
      el.innerHTML = '<p class="empty-row">还没有日历，点「生成日历」开始。</p>';
      $('#cal-export').hidden = true;
      $('#cal-save').hidden = true;
      return;
    }
    const rows = calendar.slots.map((slot) => {
      const color = PLATFORM_COLOR[slot.platform] || 'var(--ink-3)';
      return `<tr>
        <td class="day">${esc(slot.day)}<small>${esc(slot.weekday || '')}</small></td>
        <td><span class="plat" style="--c:${color}">${esc(slot.platform)}</span></td>
        <td>${esc(slot.angle)}</td>
        <td>${esc(slot.hook)}</td>
        <td>${esc(slot.goal)}</td>
        <td>${esc(slot.time)}</td>
      </tr>`;
    }).join('');
    el.innerHTML = (calendar.theme ? `<p class="cal-theme">${esc(calendar.theme)}</p>` : '')
      + `<table class="cal"><thead><tr><th>天</th><th>平台</th><th>角度</th><th>开头钩子</th><th>目标</th><th>建议时间</th></tr></thead>`
      + `<tbody>${rows}</tbody></table>`
      + (calendar.notes ? `<p class="hint">${esc(calendar.notes)}</p>` : '');
    $('#cal-export').hidden = false;
    $('#cal-save').hidden = false;
  }

  /* ---------- 渲染：历史 ---------- */

  function renderHistory(runs) {
    const el = $('#history-list');
    if (!Array.isArray(runs) || !runs.length) {
      el.innerHTML = '<p class="empty-row">还没有历史记录。生成内容后点「保存到历史记录」。</p>';
      return;
    }
    el.innerHTML = runs.map((run) => (
      `<div class="run">`
      + `<time>${esc(formatTime(run.created))}</time>`
      + `<span class="kind">${run.kind === 'calendar' ? '日历' : '内容'}</span>`
      + `<span class="brief" title="${esc(run.brief)}">${esc(run.brief)}</span>`
      + `<span class="actions"><button class="ghost" data-load="${esc(run.id)}">载入</button></span>`
      + `</div>`
    )).join('');
  }

  /* ---------- 交互：生成 / 审校 ---------- */

  function readOptions() {
    return {
      goal: $('#opt-goal').value.trim(),
      audience: $('#opt-audience').value.trim(),
      offer: $('#opt-offer').value.trim(),
      must_include: $('#opt-must').value.trim(),
      avoid_terms: $('#opt-avoid').value.trim(),
      creativity: Number($('#opt-creativity').value) || 6,
      variant: Number($('#opt-variant').value) || 1,
    };
  }

  function selectedPlatforms() {
    return $$('.chip.is-on').map((chip) => chip.dataset.platform);
  }

  async function onGenerate() {
    const brief = $('#brief').value.trim();
    if (!brief) { toast('先写一条 Brief'); return; }
    const platforms = selectedPlatforms();
    if (!platforms.length) { toast('至少选一个平台'); return; }
    const button = $('#generate');
    button.disabled = true;
    button.textContent = '生成中…';
    try {
      const data = await api('/api/generate', { method: 'POST', body: { brief, platforms, options: readOptions() } });
      state.items = Array.isArray(data.items) ? data.items : [];
      state.active = 0;
      renderTabs();
      if (state.items.length) renderItem(state.items[0]);
      const passed = state.items.filter((item) => item.review && item.review.final_rules && item.review.final_rules.passed).length;
      toast(`已生成 ${state.items.length} 篇，其中 ${passed} 篇通过规则检查`);
    } catch (error) {
      toast('生成失败：' + error.message, 4200);
    } finally {
      button.disabled = false;
      button.textContent = '生成内容';
    }
  }

  async function onRecheck() {
    const item = state.items[state.active];
    if (!item) { toast('先生成内容'); return; }
    const text = $('#draft').innerText.trim();
    if (!text) { toast('初稿是空的'); return; }
    const button = $('#recheck');
    button.disabled = true;
    button.textContent = '审校中…';
    try {
      const data = await api('/api/review', {
        method: 'POST',
        body: {
          brief: $('#brief').value.trim() || item.brief,
          platform: item.platform,
          text,
          options: readOptions(),
        },
      });
      item.review = data.review;
      item.draft_text = data.review.draft_text || text;
      renderItem(item);
      renderTabs();
      toast('已重新审校');
    } catch (error) {
      toast('审校失败：' + error.message, 4200);
    } finally {
      button.disabled = false;
      button.textContent = '保存并重新审校';
    }
  }

  async function onGenerateCalendar() {
    const brief = $('#brief').value.trim();
    if (!brief) { toast('先写一条 Brief'); return; }
    const button = $('#cal-generate');
    button.disabled = true;
    button.textContent = '生成中…';
    $('#cal-status').textContent = '';
    try {
      const data = await api('/api/calendar', {
        method: 'POST',
        body: { brief, days: Number($('#cal-days').value) || 7, platforms: selectedPlatforms() },
      });
      renderCalendar(data.calendar);
      $('#cal-status').textContent = `已生成 ${data.calendar.slots.length} 条排期`;
      toast('日历已生成');
    } catch (error) {
      toast('生成失败：' + error.message, 4200);
    } finally {
      button.disabled = false;
      button.textContent = '生成日历';
    }
  }

  /* ---------- 交互：导出 / 保存 ---------- */

  function itemMarkdown(item) {
    const review = item.review || {};
    const plan = item.plan || {};
    const rules = review.rules || {};
    const finalRules = review.final_rules || {};
    return [
      `# ${item.platform}｜${(item.brief || '').slice(0, 40)}`,
      '',
      `- 模式：${(item.meta && item.meta.mode) || ''}　耗时：${(item.meta && item.meta.elapsed_ms) || 0} ms`,
      `- 规则得分：初稿 ${rules.score ?? '-'} → 终稿 ${finalRules.score ?? '-'}`,
      '',
      '## 内容规划',
      `- 目标人群：${plan.audience || ''}`,
      `- 核心洞察：${plan.insight || ''}`,
      `- 推荐角度：${plan.recommended || ''}`,
      '',
      '## 初稿',
      item.draft_text || '',
      '',
      '## 终稿',
      review.final_text || '',
      '',
    ].join('\n');
  }

  function onExportMd() {
    const item = state.items[state.active];
    if (!item) { toast('先生成内容'); return; }
    download(`${item.platform}-${new Date().toISOString().slice(0, 10)}.md`, itemMarkdown(item), 'text/markdown;charset=utf-8');
    toast('已导出 Markdown');
  }

  function calendarCsv(calendar) {
    const head = ['天', '星期', '平台', '角度', '开头钩子', '目标', '建议时间'];
    const rows = (calendar.slots || []).map((slot) => [
      slot.day, slot.weekday, slot.platform, slot.angle, slot.hook, slot.goal, slot.time,
    ]);
    const quote = (value) => '"' + String(value ?? '').replace(/"/g, '""') + '"';
    return '\ufeff' + [head, ...rows].map((row) => row.map(quote).join(',')).join('\r\n');
  }

  function onExportCsv() {
    if (!state.calendar) { toast('先生成日历'); return; }
    download(`内容日历-${new Date().toISOString().slice(0, 10)}.csv`, calendarCsv(state.calendar), 'text/csv;charset=utf-8');
    toast('已导出 CSV');
  }

  async function saveCurrent(kind) {
    try {
      if (kind === 'calendar') {
        if (!state.calendar) { toast('先生成日历'); return; }
        await api('/api/history', {
          method: 'POST',
          body: {
            kind: 'calendar',
            brief: $('#brief').value.trim(),
            calendar: state.calendar,
            meta: { mode: state.health ? state.health.mode : '' },
          },
        });
      } else {
        if (!state.items.length) { toast('先生成内容'); return; }
        await api('/api/history', {
          method: 'POST',
          body: {
            kind: 'content',
            brief: $('#brief').value.trim(),
            items: state.items,
            meta: { mode: state.health ? state.health.mode : '' },
          },
        });
      }
      toast('已保存到历史记录');
    } catch (error) {
      toast('保存失败：' + error.message, 4200);
    }
  }

  /* ---------- 交互：历史 ---------- */

  async function loadHistory() {
    try {
      const data = await api('/api/history');
      renderHistory(data.runs);
    } catch (error) {
      toast('读取历史失败：' + error.message, 4200);
    }
  }

  async function loadRun(id) {
    try {
      const record = await api('/api/history/' + encodeURIComponent(id));
      if (record.kind === 'calendar') {
        switchView('calendar');
        renderCalendar(record.calendar);
        $('#brief').value = record.brief || $('#brief').value;
      } else {
        state.items = Array.isArray(record.items) ? record.items : [];
        state.active = 0;
        switchView('create');
        renderTabs();
        if (state.items.length) renderItem(state.items[0]);
        $('#brief').value = record.brief || $('#brief').value;
      }
      toast('已载入 ' + record.id);
    } catch (error) {
      toast('载入失败：' + error.message, 4200);
    }
  }

  /* ---------- 交互：抽屉 ---------- */

  function closeDrawer(selector) {
    const drawer = $(selector);
    drawer.hidden = true;
    if ($('#kit-drawer').hidden && $('#config-drawer').hidden) $('#scrim').hidden = true;
  }

  async function openKit() {
    $('#kit-drawer').hidden = false;
    $('#config-drawer').hidden = true;
    $('#scrim').hidden = false;
    try {
      const kit = await api('/api/brand_kit');
      $('#kit-voice').value = kit.voice || '';
      $('#kit-product').value = kit.product || '';
      $('#kit-banned').value = (kit.banned || []).join('\n');
    } catch (error) {
      toast('读取品牌资料失败：' + error.message);
    }
  }

  async function saveKit() {
    const button = $('#kit-save');
    button.disabled = true;
    try {
      const data = await api('/api/brand_kit', {
        method: 'POST',
        body: {
          voice: $('#kit-voice').value,
          product: $('#kit-product').value,
          banned: $('#kit-banned').value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean),
        },
      });
      toast(`已保存：${data.summary.sections} 个小节，${data.summary.banned.length} 个禁用词`);
      closeDrawer('#kit-drawer');
    } catch (error) {
      toast('保存失败：' + error.message, 4200);
    } finally {
      button.disabled = false;
    }
  }

  function openConfig() {
    $('#config-drawer').hidden = false;
    $('#kit-drawer').hidden = true;
    $('#scrim').hidden = false;
    const health = state.health || {};
    $('#cfg-base').value = health.base_url || '';
    $('#cfg-model').value = health.mode === 'live' ? health.model || '' : '';
    $('#cfg-mock').checked = health.mode === 'mock';
  }

  async function saveConfig() {
    const button = $('#cfg-save');
    button.disabled = true;
    try {
      const health = await api('/api/config', {
        method: 'POST',
        body: {
          model: $('#cfg-model').value.trim(),
          base_url: $('#cfg-base').value.trim(),
          api_key: $('#cfg-key').value.trim(),
          mock: $('#cfg-mock').checked,
        },
      });
      state.health = health;
      applyHealth(health);
      closeDrawer('#config-drawer');
      toast(health.mode === 'live' ? `已接入 ${health.model}` : '已切回演示模式');
    } catch (error) {
      toast('保存失败：' + error.message, 4200);
    } finally {
      button.disabled = false;
    }
  }

  /* ---------- 交互：其他绑定 ---------- */

  function updateMoreCount() {
    const ids = ['#opt-goal', '#opt-audience', '#opt-offer', '#opt-must', '#opt-avoid'];
    const filled = ids.filter((id) => $(id).value.trim()).length;
    $('#more-count').textContent = filled ? `（已填 ${filled} 项）` : '';
  }

  function applyHealth(health) {
    const badge = $('#mode-badge');
    const live = health.mode === 'live';
    badge.textContent = live ? '已接入 ' + health.model : '演示模式';
    badge.classList.toggle('is-live', live);
    $('#generate-status').textContent = live
      ? `已接入 ${health.model}，生成会调用模型（每篇约 ${health.version ? 3 : 3} 次）`
      : '演示模式：不调用模型，用示例内容走一遍流程';
  }

  function bindEvents() {
    $$('.view-tab').forEach((tab) => tab.addEventListener('click', () => switchView(tab.dataset.view)));

    $$('.chip').forEach((chip) => chip.addEventListener('click', () => chip.classList.toggle('is-on')));

    $('#opt-creativity').addEventListener('input', (event) => {
      $('#opt-creativity-out').value = event.target.value;
      updateMoreCount();
    });
    ['#opt-goal', '#opt-audience', '#opt-offer', '#opt-must', '#opt-avoid'].forEach((id) => {
      $(id).addEventListener('input', updateMoreCount);
    });

    $('#generate').addEventListener('click', onGenerate);
    $('#draft').addEventListener('input', () => {
      $('#draft').classList.add('is-dirty');
      updateCount();
    });
    $('#recheck').addEventListener('click', onRecheck);
    $('#copy-draft').addEventListener('click', () => copyText($('#draft').innerText, '已复制初稿'));
    $('#accept-final').addEventListener('click', onAcceptFinal);
    $('#save-history').addEventListener('click', () => saveCurrent('content'));
    $('#export-md').addEventListener('click', onExportMd);

    $('#cal-generate').addEventListener('click', onGenerateCalendar);
    $('#cal-export').addEventListener('click', onExportCsv);
    $('#cal-save').addEventListener('click', () => saveCurrent('calendar'));

    $('#history-refresh').addEventListener('click', loadHistory);
    $('#history-list').addEventListener('click', (event) => {
      const button = event.target.closest('[data-load]');
      if (button) loadRun(button.dataset.load);
    });

    $('#kit-button').addEventListener('click', openKit);
    $('#config-button').addEventListener('click', openConfig);
    $('#kit-close').addEventListener('click', () => closeDrawer('#kit-drawer'));
    $('#config-close')?.addEventListener('click', () => closeDrawer('#config-drawer'));
    $('#scrim').addEventListener('click', () => {
      closeDrawer('#kit-drawer');
      closeDrawer('#config-drawer');
    });
    $('#kit-save').addEventListener('click', saveKit);
    $('#cfg-save').addEventListener('click', saveConfig);

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        closeDrawer('#kit-drawer');
        closeDrawer('#config-drawer');
      }
    });
  }

  function onAcceptFinal() {
    const item = state.items[state.active];
    if (!item) { toast('先生成内容'); return; }
    const final = (item.review && item.review.final_text) || '';
    if (!final) { toast('还没有终稿'); return; }
    $('#draft').innerText = final;
    $('#draft').classList.add('is-dirty');
    updateCount();
    toast('已采用终稿，建议点「保存并重新审校」再确认一次');
  }

  /* ---------- 启动 ---------- */

  async function init() {
    bindEvents();
    $('#brief').value = SAMPLE_BRIEF;
    updateMoreCount();
    // 截图 / 演示用：?demo=1 同步预渲染一次生成结果（load 前完成，便于无头截图）
    if (new URLSearchParams(location.search).get('demo') === '1') {
      demoStatic();
    }
    try {
      const health = await api('/api/health');
      state.health = health;
      applyHealth(health);
    } catch (error) {
      toast('连接服务失败：' + error.message, 5000);
    }
  }

  function demoStatic() {
    try {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/generate', false);
      xhr.setRequestHeader('Content-Type', 'application/json');
      xhr.send(JSON.stringify({
        brief: $('#brief').value.trim(),
        platforms: selectedPlatforms().length ? selectedPlatforms() : ['小红书'],
        options: readOptions(),
      }));
      const data = JSON.parse(xhr.responseText || '{}');
      state.items = Array.isArray(data.items) ? data.items : [];
      state.active = 0;
      renderTabs();
      if (state.items.length) renderItem(state.items[0]);
    } catch (error) {
      /* 演示预渲染失败不影响正常使用 */
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
