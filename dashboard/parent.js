"use strict";
const lockIds = {};
const feedbackDrafts = new Map();
const pendingDecisions = new Set();
let renderedPage = "";
let reportSummary=null, reportChild="";
function reportQuery() {
  return `measurement_mode=${reportMode}${reportChild ? "&child_id="+encodeURIComponent(reportChild) : ""}`;
}
async function loadReport() {
  const query = reportQuery(), session = sessionInfo;
  const result = await api("/api/reports/summary?"+query);
  if (query === reportQuery() && session === sessionInfo) reportSummary = result;
}
let sessionInfo, overview, page = "overview", reportMode = "windows", policyDevice = "", refreshing = false;
function requestMarkup(items, actions = true) {
  if (!items.length) return '<p class="muted" style="margin:10px 0">Chưa có yêu cầu. Con có thể gửi từ trang của mình.</p>';
  return items.map(r => `<article class="request"><div class="row request-row"><div><h3>${r.kind==="app"?`Xin mở ${escapeHtml(overview?.applications?.find(a=>a.device_id===r.device_id&&a.app_id===r.app_id)?.rule?.label||overview?.applications?.find(a=>a.device_id===r.device_id&&a.app_id===r.app_id)?.name||"ứng dụng")} trong ${r.minutes} phút`:r.kind==="web"?"Báo trang bị chặn nhầm":`Xin thêm ${r.minutes} phút dùng máy`}</h3><span class="muted small-text">${escapeHtml(r.name)} · ${escapeHtml(r.day)}</span><p>“${escapeHtml(r.reason)}”</p>${r.status==="pending"?`<label>Phản hồi gửi cho con<input data-feedback="${escapeHtml(r.id)}" value="${escapeHtml(feedbackDrafts.get(r.id)??"")}" maxlength="500" placeholder="Viết lời nhắn cho con"></label>`:r.feedback?`<p>Phản hồi: ${escapeHtml(r.feedback)}</p>`:""}</div><div class="request-actions">${actions && r.status === "pending" ? `<button class="small" data-decision="${r.id}" data-approve="true" ${pendingDecisions.has(r.id)?"disabled":""}>Duyệt</button><button class="ghost small" data-decision="${r.id}" data-approve="false" ${pendingDecisions.has(r.id)?"disabled":""}>Từ chối</button>` : statusBadge(r.status)}</div></div></article>`).join("");
}
function render() {
  if (!overview || (sessionInfo?.role && sessionInfo.role !== "parent")) return;
  const {devices, requests, week} = overview;
  const pending = requests.filter(r => r.status === "pending");
  $("#request-count").textContent = pending.length;
  document.querySelectorAll("[data-page]").forEach(b => b.classList.toggle("selected", b.dataset.page === page));
  const editing = document.activeElement;
  const editingId = editing?.dataset?.feedback;
  if (renderedPage === page && editingId && $("#view").contains?.(editing)
      && requests.some(r => r.id === editingId && r.status === "pending")) return;
  renderedPage = page;
  if (page === "overview") {
    $("#view").innerHTML = `<section class="heading row"><div><div class="eyebrow">Mỗi ngày, một chút cân bằng</div><h1>Hôm nay của gia đình</h1><p>Theo dõi thời gian và đồng hành cùng con.</p></div><button data-add>＋ Thêm thiết bị</button></section>
    <div class="note">Thiết bị Windows tự ghi nhận hoạt động. Số liệu demo được ghi nhãn riêng. Có thể bật nhắc và khóa Windows trong mục Điều khiển. Đặt quy tắc riêng trong Ứng dụng & Lịch. Lọc tên miền qua proxy được cấu hình trong mục Lọc web.</div>
    <section class="stats" aria-label="Tổng quan hôm nay"><div class="stat"><div class="stat-label">Hoạt động Windows hôm nay</div><div class="stat-value">${duration(devices.filter(d=>d.measurement_mode==="windows").reduce((s,d) => s+d.used_seconds,0))}</div><div class="stat-detail">Demo riêng: ${duration(devices.filter(d=>d.measurement_mode!=="windows").reduce((sum,d)=>sum+d.used_seconds,0))}</div></div><div class="stat"><div class="stat-label">Thiết bị đang online</div><div class="stat-value">${devices.filter(d=>d.online).length}<span class="muted" style="font-size:17px"> / ${devices.length}</span></div><div class="stat-detail">Nhận heartbeat trong khoảng hai nhịp 60 giây gần nhất</div></div><div class="stat"><div class="stat-label">Yêu cầu chờ duyệt</div><div class="stat-value">${pending.length}</div><div class="stat-detail">Một lời nhắn từ con</div></div></section>
    <div class="section-head row"><h2>Thiết bị của con</h2><span class="muted small-text">Tự cập nhật</span></div>
    ${devices.length ? `<div class="device-grid">${devices.map(d => {const limit=Math.min(86400,d.daily_seconds+d.bonus_seconds);return `<article class="card"><div class="device-head"><div class="device-icon" aria-hidden="true">▱</div><div><h3>${escapeHtml(d.name)}</h3><div class="muted small-text">${d.measurement_mode==="windows"?"Đo Windows · tự động":"Demo · bật/tắt bằng nút"}</div></div><span class="badge ${d.online?"online":""}"><span class="dot"></span>${d.offline_expired?"Offline quá 72h · giới hạn tạm ngừng":d.online?"Online":"Offline"}</span></div><div class="row small-text"><span class="muted">Đã dùng <strong style="color:var(--ink)">${duration(d.used_seconds)}</strong></span><strong>${duration(limit)}</strong></div><div class="meter" role="progressbar" aria-label="Thời gian đã dùng" aria-valuenow="${Math.min(d.used_seconds,limit)}" aria-valuemin="0" aria-valuemax="${limit}"><span style="width:${Math.min(100,100*d.used_seconds/limit)}%"></span></div><div class="row small-text"><span class="muted">Còn lại hôm nay</span><span style="color:var(--accent);font-weight:650">${duration(Math.max(0,limit-d.used_seconds))}</span></div><p class="muted small-text" style="margin:15px 0 0">${d.online?"":"Trạng thái cuối: "}${escapeHtml(activityText[d.activity_state]||activityText.unknown)}${d.measurement_mode==="windows"&&!d.lock_on_limit?" · Khóa tự động đang tắt (bật trong Điều khiển)":""}</p><div class="card-footer"><span class="muted small-text">${d.bonus_seconds ? `Đã cộng ${duration(d.bonus_seconds)}` : "Giới hạn theo ngày"}</span><button class="secondary small" data-policy="${d.id}">Đổi giới hạn</button></div></article>`;}).join("")}</div>` : `<div class="empty"><div class="empty-symbol" aria-hidden="true">⌁</div><h3>Bắt đầu với một thiết bị</h3><p>Thêm máy của con và dùng mã ghép đôi để kết nối agent với gia đình.</p><button data-add>＋ Thêm thiết bị đầu tiên</button></div>`}
    <div class="section-head row"><h2>Lời nhắn từ con</h2><button class="ghost small" data-goto="requests">Xem tất cả →</button></div><section class="card">${requestMarkup(pending.slice(0,3))}</section>`;
  } else if (page === "requests") {
    $("#view").innerHTML = `<section class="heading"><div class="eyebrow">Lắng nghe và thỏa thuận</div><h1>Yêu cầu từ con</h1><p>Xin giờ dùng máy cộng vào tổng hạn mức ngày. Xin mở app tạm bỏ quy tắc riêng và hạn mức nhóm của app đó, tính từ lúc duyệt; vẫn chịu lịch và hạn mức chung của máy. Cả hai hết hiệu lực khi sang ngày mới.</p></section><section class="card">${requestMarkup(requests)}</section>`;
  } else if (page === "audit") {
    $("#view").innerHTML=renderAudit();
  } else if (page === "family") {
    $("#view").innerHTML=renderFamily(overview);
  } else if (page === "web") {
    $("#view").innerHTML=renderWeb(overview);
  } else if (page === "apps") {
    $("#view").innerHTML=renderApplications(overview);
  } else if (page === "controls") {
    const windows = devices.filter(d=>d.measurement_mode==="windows");
    $("#view").innerHTML = `<section class="heading"><div class="eyebrow">Nhắc con trước mỗi thay đổi</div><h1>Điều khiển máy Windows</h1><p>Hiện cửa sổ nhắc lưu bài trong 30 giây, sau đó yêu cầu Windows khóa màn hình.</p></section>
    <div class="note">Bản lab có nút hoãn 10 phút trên máy con. Sau mỗi lần xử lý, khóa tự động nghỉ 10 phút để con có thể đăng nhập và xin thêm giờ. Chưa chống việc tắt agent hoặc tự mở khóa.</div><div class="note">Tạm dừng 15 phút: ngừng cộng giờ và ngừng thực thi tự động, không buộc con rời máy. Bỏ hạn mức hôm nay: vẫn đo giờ, vẫn giữ chặn app, lịch và DNS. Ngoại lệ có thời hạn và vẫn hết hạn khi offline.</div>
    ${windows.length?`<section class="device-grid">${windows.map(d=>`<article class="card"><div class="row"><h2 style="margin:0">${escapeHtml(d.name)}</h2><span class="badge ${d.online?"online":""}">${d.offline_expired?"Offline quá 72h · giới hạn tạm ngừng":d.online?"Online":"Offline"}</span></div><p class="muted">${escapeHtml(d.control_status)}</p><p>Khóa khi hết hạn mức: <strong>${d.lock_on_limit?"Đang bật":"Đang tắt"}</strong></p><div class="form-actions" style="flex-wrap:wrap;justify-content:flex-start"><button class="secondary small" data-auto="${d.id}" data-enabled="${!d.lock_on_limit}">${d.lock_on_limit?"Tắt khóa tự động":"Bật khóa tự động"}</button><button class="small" data-lock="${d.id}" ${!d.online||!d.control_ready?"disabled":""}>Nhắc & khóa sau 30 giây</button><button class="small" data-urgent="${d.id}" data-urgent-action="lock" ${!d.online?"disabled":""}>Khóa ngay</button><button class="secondary small" data-urgent="${d.id}" data-urgent-action="unlock" ${!d.online?"disabled":""}>Cho dùng lại 15 phút</button><button class="secondary small" data-urgent="${d.id}" data-urgent-action="add_time" ${!d.online?"disabled":""}>Cộng 15 phút</button></div><p class="muted small-text">Hạn mức ${duration(d.daily_seconds)} + ${duration(d.bonus_seconds)} được cộng; đã dùng ${duration(d.used_seconds)}. Lệnh hết hạn sau 120 giây.</p>${renderExceptions(d)}</article>`).join("")}</section>`:'<section class="card"><p>Chưa có hồ sơ Windows. Chạy run_windows.cmd và ghép thiết bị trước.</p></section>'}
    <div class="section-head"><h2>Lịch sử lệnh từ phụ huynh</h2><p class="muted small-text">Yêu cầu hủy cần agent xác nhận; không thể thu hồi khi Windows đã nhận lệnh khóa.</p></div><section class="card">${(overview.commands||[]).length?overview.commands.map(c=>`<article class="request"><div class="row"><strong>${escapeHtml(c.name)}</strong>${controlBadge(c.status)}</div><p class="small-text">${escapeHtml(c.detail)}</p><div class="row"><span class="muted small-text">${new Date(c.created*1000).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"})}</span>${["queued","warning"].includes(c.status)?`<button class="ghost small" data-cancel-lock="${c.id}">Hủy lệnh</button>`:""}</div></article>`).join(""):'<p class="muted">Chưa gửi lệnh. Kết quả sẽ cập nhật sau mỗi nhịp đồng bộ.</p>'}</section>`;
  } else {
    const days=reportSummary?.week || (reportChild ? [] : week).map(d=>({...d,seconds:reportMode==="windows"?(d.windows_seconds||0):(d.demo_seconds||0)}));
    const total = days.reduce((s,d)=>s+d.seconds,0), max = Math.max(60,...days.map(d=>d.seconds));
    $("#view").innerHTML = `<section class="heading"><div class="eyebrow">Nhìn lại cùng con</div><h1>Báo cáo 7 ngày</h1><p>${reportMode==="windows"?"Thời gian hoạt động do agent Windows ghi nhận.":"Thời gian từ bộ đếm demo bằng nút; không phải hoạt động Windows."}</p></section><div class="report-toolbar"><label class="report-filter">Hồ sơ trẻ<select data-report-child><option value="">Tất cả các con</option>${(overview.children||[]).map(c=>`<option value="${escapeHtml(c.id)}" ${c.id===reportChild?"selected":""}>${escapeHtml(c.name)}</option>`).join("")}</select></label><div class="report-modes"><button data-report="windows" class="${reportMode==="windows"?"":"ghost"}">Hoạt động Windows</button><button data-report="demo" class="${reportMode==="demo"?"":"ghost"}">Dữ liệu demo</button></div></div><div class="report"><section class="card"><div class="row"><h2 style="margin:0">Thời gian mỗi ngày</h2><span class="badge">UTC+7</span></div><div class="chart" aria-label="Biểu đồ thời gian 7 ngày">${days.map(d=>`<div class="bar-group"><span class="bar-value">${duration(d.seconds)}</span><div class="bar-track"><div class="bar-fill" style="height:${100*d.seconds/max}%"></div></div><span class="bar-label">${d.day.slice(8)}/${d.day.slice(5,7)}</span></div>`).join("")}</div></section><section class="card"><div class="stat-label">Tổng thời gian 7 ngày</div><div class="stat-value">${duration(total)}</div><p class="muted small-text">${reportMode==="windows"?"Chỉ tính các khoảng đang hoạt động trong phiên Windows, theo ngưỡng nghỉ của agent. Bảng bên dưới thống kê ứng dụng ở phía trước khi con hoạt động.":"Chỉ gồm thời gian khi bộ đếm demo đang chạy."} Ngày chưa sử dụng có giá trị 0.</p><hr style="border:0;border-top:1px solid var(--line);margin:25px 0"><strong class="small-text">Minh bạch với con</strong><p class="muted small-text" style="margin-top:8px">Không chụp màn hình hoặc đọc tin nhắn. Báo cáo ứng dụng không gồm tên tài liệu hoặc URL đã mở.</p></section></div>`;
    if(reportMode==="windows")$("#view").innerHTML+=renderAppReport((overview.applications||[]).filter(a=>!reportChild||devices.some(d=>d.id===a.device_id&&d.child_id===reportChild)));
    if(reportSummary){const d=reportSummary;$("#view").innerHTML+=childWeekChart((d.weeks||[]).map(w=>({day:`${w.start} – ${w.end}`, seconds:w.seconds})), "Thời gian dùng máy theo tuần");$("#view").innerHTML+=`<section class="card"><h2>Trang và lần chặn · 7 ngày</h2><p>Đã chặn ${d.blocked_count} lần.</p><h3>Top 10 ứng dụng</h3>${d.top_apps.map(a=>`<p>${escapeHtml(a.subject)} · ${duration(a.seconds)}</p>`).join("")||"Chưa có dữ liệu"}<h3>Top 10 tên miền</h3>${d.top_domains.map(a=>`<p>${escapeHtml(a.subject)} · ${a.queries} lượt DNS</p>`).join("")||"Chưa có dữ liệu"}<div class="form-actions"><button data-export="csv">Tải CSV tuần</button><button data-export="pdf">Tải PDF tuần</button></div></section>`;}
  }
}
function isEditingView() {
  const active = document.activeElement;
  return Boolean(active && active.matches?.("[data-report-child],[data-feedback]") && ($("#view").contains?.(active) ?? true));
}
async function refresh(force = false) {
  if (refreshing || !sessionInfo?.authenticated || (sessionInfo.role && sessionInfo.role !== "parent")) return;
  refreshing = true;
  try {
    overview = await api("/api/parent/overview");
    if(page==="reports")await loadReport();
    if(page==="audit")auditData=await api(`/api/parent/audit?offset=${auditOffset}&limit=20`);
    $("#connection").className = "badge online";
    $("#connection").innerHTML = '<span class="dot"></span>Đã kết nối';
    if (force || !isEditingView()) render();
  } catch (error) {
    $("#connection").className = "badge error";
    $("#connection").textContent = "Mất kết nối · đang giữ số liệu cũ";
    if (error.status === 401) { sessionInfo.authenticated=false; await loadSession(); }
  } finally { refreshing=false; }
}
async function showChildReport(mode) {
  reportMode = mode;
  const session = sessionInfo;
  const [data,audit] = await Promise.all([api("/api/reports/summary?measurement_mode="+mode), api("/api/child/audit")]);
  if (reportMode !== mode || session !== sessionInfo) return;
  const weeksMarkup = (data.weeks||[]).length ? childWeekChart(data.weeks.map(w=>({day:`${w.start} – ${w.end}`, seconds:w.seconds})), "Thời gian em dùng máy theo tuần") : "";
  $("#view").innerHTML=`<section class="card"><h1>Hôm nay em đã dùng gì</h1><div><button data-child-mode="windows" aria-pressed="${mode==="windows"}">Hoạt động Windows</button> <button data-child-mode="demo" aria-pressed="${mode==="demo"}">Dữ liệu demo</button></div><p>Em đã dùng ${duration(data.today_seconds)} hôm nay. Bố mẹ xem cùng các số liệu này.</p>${childSummaryCards(data)}${childWeekChart(data.week)}${weeksMarkup}<h2>Ứng dụng em dùng nhiều</h2>${data.top_apps.map(a=>`<p>${escapeHtml(a.subject)}: ${duration(a.seconds)}</p>`).join("")||"Chưa có"}<h2>Trang em ghé</h2>${data.top_domains.map(a=>`<p>${escapeHtml(a.subject)}: ${a.queries} lượt</p>`).join("")||"Chưa có"}<p>Đã chặn ${data.blocked_count} lần.</p><h2>Nhật ký bố mẹ đổi luật</h2>${childAudit(audit.items)}</section>`;
}

async function loadSession() {
  try {
    feedbackDrafts.clear(); pendingDecisions.clear(); renderedPage="";
    overview=null; auditData=null; reportSummary=null; reportChild=""; reportMode="windows"; $("#view").innerHTML="";
    sessionInfo = await api("/api/session"); csrf=sessionInfo.csrf || "";
    document.querySelectorAll("[data-page]").forEach(b=>{b.hidden=sessionInfo.role!=="parent";});
    $("#auth").hidden = sessionInfo.authenticated; $("#app").hidden = !sessionInfo.authenticated;
    $("#auth-title").textContent = sessionInfo.setup_required ? "Chào gia đình mình!" : "Chào mừng trở lại";
    $("#auth-description").textContent = sessionInfo.setup_required ? "Tạo mật khẩu phụ huynh để bắt đầu. Hãy nhớ mật khẩu này cho lần mở sau." : "Đăng nhập để xem thời gian và duyệt yêu cầu của con.";
    $("#auth-submit").textContent = sessionInfo.setup_required ? "Tạo tài khoản phụ huynh" : "Đăng nhập";
    $("#password").autocomplete = sessionInfo.setup_required ? "new-password" : "current-password";
    $("#auth-submit").disabled=false;
    if(sessionInfo.authenticated && sessionInfo.role === "child-view"){
      await showChildReport(reportMode);
    } else if(sessionInfo.authenticated && sessionInfo.role === "admin"){
      $("#view").innerHTML='<section class="card"><h1>Quản trị hệ thống</h1><p>Tài khoản này quản lý người dùng qua API quản trị, không tự có quyền xem báo cáo của trẻ.</p></section>';
    } else if(sessionInfo.authenticated) await refresh();
  } catch(error) { $("#auth-title").textContent="Chưa kết nối được server"; $("#auth-error").textContent=error.message; }
}
$("#auth-form").addEventListener("submit", async event => {
  event.preventDefault(); const button=$("#auth-submit"); button.disabled=true; $("#auth-error").textContent="";
  try { sessionInfo=await api(sessionInfo.setup_required?"/api/setup":"/api/login","POST",{username:$("#username").value,password:$("#password").value,...(!sessionInfo.setup_required&&$("#new-password").value?{new_password:$("#new-password").value}:{})}); csrf=sessionInfo.csrf; $("#password").value=""; $("#new-password").value=""; await loadSession(); }
  catch(error){$("#auth-error").textContent=error.message;} finally{button.disabled=false;}
});
$("#logout").addEventListener("click",async()=>{try{await api("/api/logout","POST",{});await loadSession();}catch(e){toast(e.message);}});
async function changeReport() {
  reportSummary = null;
  render();
  try { await loadReport(); render(); } catch(error) { toast(error.message); }
}
document.addEventListener("change", async event => {
  if (event.target.matches("[data-report-child]")) {
    reportChild = event.target.value;
    await changeReport();
  }
});
document.addEventListener("input", event => {
  const requestId = event.target.dataset?.feedback;
  if (requestId) feedbackDrafts.set(requestId, event.target.value);
});
document.addEventListener("click", async event => {
  const target=event.target.closest("button"); if(!target)return;
  if(target.hasAttribute("data-close"))target.closest("dialog").close();
  if(target.dataset.childMode && sessionInfo?.role==="child-view"){try{await showChildReport(target.dataset.childMode);}catch(error){toast(error.message);}return;}
  if(target.dataset.report){reportMode=target.dataset.report;await changeReport();}
  if(target.dataset.export){try{const response=await fetch(`/api/reports/export?format=${target.dataset.export}&${reportQuery()}`,{credentials:"same-origin"});if(!response.ok)throw new Error("Không tải được báo cáo.");const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=`ogk-week.${target.dataset.export}`;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);}catch(e){toast(e.message);}}
  if(target.dataset.page||target.dataset.goto){page=target.dataset.page||target.dataset.goto;render();if(page==="audit"||page==="reports")await refresh();}
  if(target.hasAttribute("data-add")){$("#pair-form").hidden=false;$("#pair-result").hidden=true;$("#pair-form").reset();$("#pair-error").textContent="";const children=await api("/api/parent/children");$("#pair-child").innerHTML='<option value="">Tạo hồ sơ mới</option>'+children.items.map(c=>`<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");$("#pair-target").innerHTML='<option value="">Máy mới</option>'+overview.devices.map(d=>`<option value="${d.id}">${escapeHtml(d.name)} (ghép lại)</option>`).join("");$("#pair-dialog").showModal();}
  if(target.dataset.policy){const device=overview.devices.find(d=>d.id===target.dataset.policy);policyDevice=device.id;$("#policy-device").textContent=device.name;$("#weekday-minutes").value=(device.weekday_seconds||device.daily_seconds)/60;$("#weekend-minutes").value=(device.weekend_seconds||device.daily_seconds)/60;$("#policy-error").textContent="";$("#policy-dialog").showModal();}
  if(target.dataset.lock){const id=target.dataset.lock;lockIds[id] ||= crypto.randomUUID();target.disabled=true;try{await api(`/api/parent/devices/${id}/commands`,"POST",{id:lockIds[id]});delete lockIds[id];toast("Đã gửi. Con sẽ thấy cửa sổ nhắc lưu bài trước khi khóa.");await refresh();}catch(e){toast(e.message);}finally{target.disabled=false;}}
  if(target.dataset.urgent){target.disabled=true;const action=target.dataset.urgentAction,key=target.dataset.urgent+':'+action;lockIds[key]||=crypto.randomUUID();try{await api(`/api/parent/devices/${target.dataset.urgent}/urgent`,"POST",{id:lockIds[key],action});delete lockIds[key];toast("Đã gửi lệnh khẩn qua WebSocket. Chờ thiết bị xác nhận.");await refresh();}catch(e){toast(e.message);}finally{target.disabled=false;}}
  if(target.dataset.auto){target.disabled=true;try{await api(`/api/parent/devices/${target.dataset.auto}/control-policy`,"PUT",{lock_on_limit:target.dataset.enabled==="true"});toast("Đã lưu; agent sẽ báo khi đã nhận chính sách.");await refresh();}catch(e){toast(e.message);}finally{target.disabled=false;}}
  if(target.dataset.cancelLock){target.disabled=true;try{await api(`/api/parent/commands/${target.dataset.cancelLock}/cancel`,"POST",{});toast("Đang gửi yêu cầu hủy; chờ agent xác nhận.");await refresh();}catch(e){toast(e.message);}finally{target.disabled=false;}}
  if(target.dataset.decision){
    const id=target.dataset.decision;
    if(pendingDecisions.has(id))return;
    const input=target.closest(".request").querySelector("[data-feedback]");
    const feedback=input?.value??feedbackDrafts.get(id)??"";
    feedbackDrafts.set(id,feedback);
    pendingDecisions.add(id);
    target.closest(".request").querySelectorAll("[data-decision]").forEach(button=>{button.disabled=true;});
    try{
      await api(`/api/parent/requests/${id}/decision`,"POST",{approved:target.dataset.approve==="true",feedback});
      feedbackDrafts.delete(id);
      toast(target.dataset.approve==="true"?"Đã duyệt yêu cầu của con.":"Đã từ chối yêu cầu.");
      await refresh(true);
    }catch(error){toast(error.message);}
    finally{
      pendingDecisions.delete(id);
      target.closest(".request")?.querySelectorAll("[data-decision]").forEach(button=>{button.disabled=false;});
      render();
    }
  }
});
$("#pair-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{let childId=$("#pair-child").value;if(!childId){const child=await api("/api/parent/children","POST",{name:$("#pair-child-name").value,age_band:$("#pair-age").value});childId=child.id;}
const result=await api("/api/parent/pair-codes","POST",{name:$("#device-name").value,child_id:childId,target_device_id:$("#pair-target").value||null,parent_acknowledged:$("#parent-consent").checked,notice_version:"ogk-2.1"});$("#pair-code").textContent=result.code;$("#pair-form").hidden=true;$("#pair-result").hidden=false;}catch(e){$("#pair-error").textContent=e.message;}finally{button.disabled=false;}});
$("#policy-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{await api(`/api/parent/devices/${policyDevice}/policy`,"PUT",{weekday_minutes:Number($("#weekday-minutes").value),weekend_minutes:Number($("#weekend-minutes").value)});$("#policy-dialog").close();toast("Đã lưu giới hạn. Agent sẽ nhận ở lần đồng bộ tiếp theo.");await refresh();}catch(e){$("#policy-error").textContent=e.message;}finally{button.disabled=false;}});
loadSession(); setInterval(refresh,2000);

$("#pair-target").addEventListener("change",()=>{const d=overview?.devices.find(d=>d.id===$("#pair-target").value);if(d)$("#pair-child").value=d.child_id;});
