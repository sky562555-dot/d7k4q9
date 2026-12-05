"use strict";
/* 자료는 textContent와 href로만 넣는다. 숫자는 report.json 값을 그대로 쓴다. */

const FLAG_KO = {
  top_gainer: "상승 상위", top_loser: "하락 상위", big_move: "±5% 이상",
  volume_spike: "거래량 급증", high_52w: "52주 신고가", low_52w: "52주 신저가",
};
const FLOWS = [
  ["foreign_buy", "외국인 순매수"], ["foreign_sell", "외국인 순매도"],
  ["inst_buy", "기관 순매수"], ["inst_sell", "기관 순매도"],
];
const ACTION_KO = { up: "상향", down: "하향", init: "신규", main: "유지", reit: "재확인" };
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const $ = (id) => document.getElementById(id);

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}
function link(url, text) {
  if (typeof url !== "string" || !url.startsWith("https://")) return el("span", null, text);
  const a = el("a", null, text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
const isNum = (v) => typeof v === "number" && isFinite(v);
function num(v, digits) {
  if (!isNum(v)) return "-";
  return v.toLocaleString("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
function pct(v) {
  if (!isNum(v)) return "-";
  return (v > 0 ? "+" : "") + v.toFixed(2) + "%";
}
function tone(v) {
  if (!isNum(v) || v === 0) return "flat";
  return v > 0 ? "up" : "down";
}
function price(stock) {
  return num(stock.close, stock.market === "US" ? 2 : 0);
}
function heatColor(v) {
  if (!isNum(v) || v === 0) return "#eef0f3";
  const a = (0.12 + Math.min(Math.abs(v), 3) / 3 * 0.5).toFixed(2);
  return v > 0 ? `rgba(217,45,32,${a})` : `rgba(29,95,209,${a})`;
}
function host(url) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return "출처"; }
}

function table(headers, rows) {
  const box = el("div", "scroll");
  const t = el("table");
  const hr = el("tr");
  headers.forEach(([text, cls]) => hr.appendChild(el("th", cls, text)));
  const thead = el("thead");
  thead.appendChild(hr);
  t.appendChild(thead);
  const body = el("tbody");
  rows.forEach((cells) => {
    const tr = el("tr");
    cells.forEach((cell, i) => {
      const td = el("td", headers[i][1]);
      if (cell instanceof Node) td.appendChild(cell);
      else if (cell !== null && cell !== undefined) td.textContent = String(cell);
      tr.appendChild(td);
    });
    body.appendChild(tr);
  });
  t.appendChild(body);
  box.appendChild(t);
  return box;
}
function block(panel, title, node) {
  panel.appendChild(el("h3", null, title));
  panel.appendChild(node);
}
function pctNode(v) { return el("span", tone(v), pct(v)); }

function nameCell(s) {
  const box = el("div");
  box.appendChild(el("div", null, s.name));
  box.appendChild(el("div", "t", s.ticker + (s.sector ? " · " + s.sector : "")));
  (s.flags || []).forEach((f) => box.appendChild(el("span", "tag", FLAG_KO[f] || f)));
  return box;
}
function reasonCell(s, report) {
  const box = el("div");
  const reason = ((report.commentary || {}).reasons || {})[s.ticker];
  if (reason && reason.text) {
    box.appendChild(el("div", null, reason.text));
    const sources = reason.sources || [];
    if (sources.length) {
      const src = el("div", "src");
      sources.forEach((u) => src.appendChild(link(u, host(u))));
      box.appendChild(src);
    }
  }
  const news = (report.news || {})[s.ticker] || [];
  if (news.length) {
    const d = el("details");
    d.appendChild(el("summary", null, `관련 기사 ${news.length}건`));
    const ul = el("ul");
    news.forEach((n) => {
      const li = el("li");
      li.appendChild(link(n.url, n.title));
      if (n.source) li.appendChild(el("span", "flat", " · " + n.source));
      ul.appendChild(li);
    });
    d.appendChild(ul);
    box.appendChild(d);
  }
  return box;
}
function moversTable(stocks, report) {
  return table(
    [["종목", "name"], ["종가", "num"], ["등락률", "num"], ["거래량 배수", "num"], ["움직인 이유 · 출처", "reason"]],
    stocks.map((s) => [nameCell(s), price(s), pctNode(s.change_pct),
      isNum(s.volume_ratio) ? s.volume_ratio.toFixed(1) + "배" : "-", reasonCell(s, report)]),
  );
}
function heat(sectors) {
  const box = el("div", "heat");
  sectors.forEach((s) => {
    const c = el("div", "cell");
    c.style.background = heatColor(s.change_pct);
    c.appendChild(el("span", "n", s.name));
    c.appendChild(el("span", "c", pct(s.change_pct)));
    box.appendChild(c);
  });
  return box;
}
function ratingTable(items) {
  return table(
    [["종목", "name"], ["증권사", null], ["변경", null], ["의견", null], ["목표가", "num"], ["출처", null]],
    items.map((x) => [
      nameCell({ name: x.name, ticker: x.ticker }), x.firm || "-", ACTION_KO[x.action] || x.action || "-",
      [x.from_grade, x.to_grade].filter(Boolean).join(" → ") || "-",
      isNum(x.target_price) ? num(x.target_price, 2) : "-", link(x.url, "보기"),
    ]),
  );
}
function earningsTable(items, reported) {
  return table(
    [["종목", "name"], ["날짜", null], ["EPS 실제", "num"], ["EPS 예상", "num"]],
    items.map((e) => [nameCell({ name: e.name, ticker: e.ticker }), e.date,
      reported ? num(e.eps_actual, 2) : "-", num(e.eps_estimate, 2)]),
  );
}
function summary(panel, text) {
  if (text) panel.appendChild(el("p", "summary", text));
}

function renderUS(panel, r) {
  const us = r.us;
  summary(panel, r.commentary.us_summary);
  if (us.closed) { panel.appendChild(el("p", "closed", "휴장")); return; }
  if (us.sectors.length) block(panel, "섹터 지도", heat(us.sectors));
  if (us.movers.length) block(panel, `급등락 · 거래량 급증 (${us.movers.length}종목)`, moversTable(us.movers, r));
  if (us.earnings_reported.length) block(panel, "실적 발표", earningsTable(us.earnings_reported, true));
  if (us.rating_changes.length) block(panel, "투자의견 · 목표가 변경", ratingTable(us.rating_changes));
}
function renderKR(panel, r) {
  const kr = r.kr;
  summary(panel, r.commentary.kr_summary);
  if (kr.closed) { panel.appendChild(el("p", "closed", "휴장")); return; }
  if (kr.source === "none") panel.appendChild(el("p", "empty", "오늘은 한국 종목 자료를 받지 못해 표가 비어 있습니다."));
  if (kr.source === "cache") panel.appendChild(el("p", "empty", "종목 목록과 업종은 지난번에 받아 둔 자료를 썼습니다."));
  if (kr.sectors.length) block(panel, "업종 지도 (코스피)", heat(kr.sectors));
  if (kr.movers.length) block(panel, `급등락 · 거래량 급증 (${kr.movers.length}종목)`, moversTable(kr.movers, r));
  const flows = kr.flows || {};
  if (FLOWS.some(([k]) => (flows[k] || []).length)) {
    const grid = el("div", "flows");
    FLOWS.forEach(([key, label]) => {
      const items = flows[key] || [];
      if (!items.length) return;
      const box = el("div");
      box.appendChild(el("div", "tag", label));
      box.appendChild(table([["종목", "name"], ["억원", "num"]],
        items.map((f) => [f.name, num(f.net_value / 1e8, 0)])));
      grid.appendChild(box);
    });
    block(panel, "수급 (순매수 금액)", grid);
  }
  if (kr.disclosures.length) {
    block(panel, "공시", table([["종목", "name"], ["제목", null]],
      kr.disclosures.map((d) => [nameCell({ name: d.name, ticker: d.ticker }), link(d.url, d.title)])));
  }
  if (kr.rating_changes.length) block(panel, "투자의견 · 목표가 변경", ratingTable(kr.rating_changes));
}
function renderSemis(panel, r) {
  const semis = r.semis;
  summary(panel, r.commentary.semis_summary);
  const line = el("p", "summary", "필라델피아 반도체 지수 ");
  line.appendChild(pctNode(semis.index_change_pct));
  panel.appendChild(line);
  if (semis.stocks.length) block(panel, "반도체 주요 종목", moversTable(semis.stocks, r));
}
function renderInst(panel, r) {
  summary(panel, r.commentary.institutions_summary);
  const all = r.us.rating_changes.concat(r.kr.rating_changes);
  if (all.length) block(panel, `투자의견 · 목표가 변경 (${all.length}건)`, ratingTable(all));
  else panel.appendChild(el("p", "empty", "오늘 확인된 투자의견 변경이 없습니다."));
}
function renderCal(panel, r) {
  let any = false;
  if (r.calendar.length) {
    any = true;
    block(panel, "경제 일정", table([["날짜", null], ["나라", null], ["내용", null]],
      r.calendar.map((e) => [e.date, e.country, e.title])));
  }
  if (r.us.earnings_upcoming.length) {
    any = true;
    block(panel, "실적 발표 예정 (미국)", earningsTable(r.us.earnings_upcoming, false));
  }
  if (!any) panel.appendChild(el("p", "empty", "등록된 일정이 없습니다."));
}

/* ---- 이슈 탭과 기사 창 ---- */
const STAMP_RE = /^\d{4}-(\d{2})-(\d{2})T(\d{2}:\d{2})/;
function stamp(iso) {
  const m = typeof iso === "string" ? STAMP_RE.exec(iso) : null;
  return m ? `${Number(m[1])}/${Number(m[2])} ${m[3]}` : "";
}
function sourceIndex(r) {
  const idx = new Map();
  (r.issues || []).forEach((i) => idx.set(i.url, i));
  Object.values(r.news || {}).forEach((list) => (list || []).forEach((n) => { if (!idx.has(n.url)) idx.set(n.url, n); }));
  r.us.rating_changes.concat(r.kr.rating_changes).forEach((x) => {
    if (x.url && !idx.has(x.url)) idx.set(x.url, { title: `${x.name} 투자의견 · 목표가 변경`, source: x.firm || "" });
  });
  (r.kr.disclosures || []).forEach((d) => { if (!idx.has(d.url)) idx.set(d.url, { title: `${d.name} 공시: ${d.title}`, source: "전자공시" }); });
  return idx;
}
function sourceList(urls, idx) {
  const ul = el("ul", "srclist");
  urls.forEach((u) => {
    const meta = idx.get(u) || {};
    const li = el("li");
    li.appendChild(el("div", "st", meta.title || host(u)));
    const line = el("div", "sm", [meta.source || host(u), stamp(meta.published)].filter(Boolean).join(" · ") + " · ");
    line.appendChild(link(u, "원문 보기"));
    li.appendChild(line);
    ul.appendChild(li);
  });
  return ul;
}
function issueBody(issue, idx, heading) {
  const box = el("div", "issue");
  box.appendChild(el(heading, null, issue.title_ko));
  const tags = el("div", "tags");
  tags.appendChild(el("span", "tag", issue.category));
  tags.appendChild(el("span", "tag", issue.basis === "본문" ? "본문을 읽고 요약" : "제목 기준 (본문을 읽지 못함)"));
  box.appendChild(tags);
  box.appendChild(el("p", "isum", issue.summary));
  return box;
}
function openModal(fill) {
  const body = $("modal-body");
  body.replaceChildren();
  fill(body);
  const modal = $("modal");
  if (typeof modal.showModal === "function") { if (!modal.open) modal.showModal(); } else modal.setAttribute("open", "");
  body.scrollTop = 0;
}
function closeModal() {
  const modal = $("modal");
  if (typeof modal.close === "function" && modal.open) modal.close(); else modal.removeAttribute("open");
}
function openIssue(issue, idx) {
  openModal((body) => {
    const box = issueBody(issue, idx, "h2");
    box.firstChild.id = "modal-title";
    body.appendChild(box);
    body.appendChild(el("h3", null, `출처 ${issue.sources.length}건`));
    body.appendChild(sourceList(issue.sources, idx));
    body.appendChild(el("p", "note", "요약은 AI가 직접 쓴 글이며 기사 원문이 아닙니다."));
  });
}
function openHeadline(text, urls, r, idx) {
  openModal((body) => {
    const title = el("h2", null, text);
    title.id = "modal-title";
    body.appendChild(title);
    const related = (r.commentary.issues || []).filter((i) => i.sources.some((u) => urls.includes(u)));
    related.forEach((issue) => body.appendChild(issueBody(issue, idx, "h3")));
    body.appendChild(el("h3", null, `근거 기사 ${urls.length}건`));
    body.appendChild(sourceList(urls, idx));
  });
}
function renderIssues(panel, r, idx) {
  const grid = el("div", "cards");
  (r.commentary.issues || []).forEach((issue) => {
    const card = el("button", "card");
    card.type = "button";
    const tags = el("div", "tags");
    tags.appendChild(el("span", "tag", issue.category));
    if (issue.basis !== "본문") tags.appendChild(el("span", "tag", "제목 기준"));
    card.appendChild(tags);
    card.appendChild(el("div", "ct", issue.title_ko));
    card.appendChild(el("div", "cs", issue.summary));
    const names = [...new Set(issue.sources.map((u) => (idx.get(u) || {}).source || host(u)))];
    card.appendChild(el("div", "cm", names.join(" · ")));
    card.addEventListener("click", () => openIssue(issue, idx));
    grid.appendChild(card);
  });
  panel.appendChild(grid);
}

let firstRender = true;
function render(r) {
  document.title = `시장 일일 보고서 ${r.date}`;
  $("basis").textContent =
    `미국 장 ${r.us.session_date}${r.us.closed ? "(휴장)" : ""} · 한국 장 ${r.kr.session_date || "-"}${r.kr.closed ? "(휴장)" : ""} 기준`;
  const head = $("headline");
  head.replaceChildren();
  const idx = sourceIndex(r);
  const lineSources = r.commentary.headline_sources || [];
  r.commentary.headline.forEach((t, i) => {
    const urls = Array.isArray(lineSources[i]) ? lineSources[i] : [];
    if (!urls.length) { head.appendChild(el("li", null, t)); return; }
    const li = el("li");
    const btn = el("button", "hl", t);
    btn.type = "button";
    btn.appendChild(el("span", "tag", `근거 ${urls.length}건`));
    btn.addEventListener("click", () => openHeadline(t, urls, r, idx));
    li.appendChild(btn);
    head.appendChild(li);
  });
  const temps = $("temperature");
  temps.replaceChildren();
  r.temperature.forEach((t) => {
    const box = el("div", "temp");
    box.appendChild(el("div", "n", t.name));
    box.appendChild(el("div", "v", num(t.value, 2)));
    box.appendChild(el("div", "c " + tone(t.change_pct), pct(t.change_pct)));
    if (typeof t.date === "string" && DATE_RE.test(t.date)) {
      box.appendChild(el("div", "d", `${Number(t.date.slice(5, 7))}/${Number(t.date.slice(8, 10))} 기준`));
    }
    temps.appendChild(box);
  });
  const renderers = { us: renderUS, kr: renderKR, semis: renderSemis, inst: renderInst, cal: renderCal };
  Object.keys(renderers).forEach((key) => {
    const panel = $("panel-" + key);
    panel.replaceChildren();
    renderers[key](panel, r);
  });
  // 이슈가 없는 보고서(예전 형식 포함)는 이슈 탭을 숨긴다
  closeModal();
  const hasIssues = (r.commentary.issues || []).length > 0;
  $("panel-issue").replaceChildren();
  if (hasIssues) renderIssues($("panel-issue"), r, idx);
  $("tab-issue").hidden = !hasIssues;
  const onIssue = $("tab-issue").getAttribute("aria-selected") === "true";
  if (firstRender || (onIssue && !hasIssues)) showTab(hasIssues ? "issue" : "us");
  firstRender = false;
  $("report").hidden = false;
  $("status").hidden = true;
}

function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => {
    const on = b.dataset.tab === name;
    b.setAttribute("aria-selected", on ? "true" : "false");
    $("panel-" + b.dataset.tab).hidden = !on;
  });
}
function fail(text) {
  $("report").hidden = true;
  $("status").hidden = false;
  $("status").textContent = text;
}
async function getJSON(path) {
  const res = await fetch(path, { cache: "no-store" });
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}

let dates = [];
async function load(date, push) {
  const sel = $("dates");
  sel.value = date;
  const i = dates.indexOf(date);
  $("prev").disabled = i < 0 || i >= dates.length - 1;
  $("next").disabled = i <= 0;
  if (push) history.pushState(null, "", "?date=" + date);
  try {
    render(await getJSON(`data/${date}/report.json`));
  } catch (e) {
    fail(`${date} 보고서를 찾지 못했습니다.`);
  }
}
function current() {
  const q = new URLSearchParams(location.search).get("date");
  return q && DATE_RE.test(q) ? q : dates[0];
}
async function start() {
  try {
    const index = await getJSON("data/index.json");
    dates = (index.dates || []).filter((d) => typeof d === "string" && DATE_RE.test(d));
  } catch (e) {
    dates = [];
  }
  if (!dates.length) { fail("아직 발행된 보고서가 없습니다."); return; }
  const sel = $("dates");
  dates.forEach((d) => {
    const o = el("option", null, d);
    o.value = d;
    sel.appendChild(o);
  });
  sel.addEventListener("change", () => load(sel.value, true));
  $("prev").addEventListener("click", () => load(dates[dates.indexOf(sel.value) + 1], true));
  $("next").addEventListener("click", () => load(dates[dates.indexOf(sel.value) - 1], true));
  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
  $("modal-close").addEventListener("click", closeModal);
  $("modal").addEventListener("click", (e) => { if (e.target === $("modal")) closeModal(); });   // 바깥(어두운 곳) 클릭
  window.addEventListener("popstate", () => load(current(), false));
  load(current(), false);
}
start();
