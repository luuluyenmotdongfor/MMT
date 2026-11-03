"use strict";
let sessionInfo, overview, page = "overview", policyDevice = "", refreshing = false;
function requestMarkup(items, actions = true) {
  if (!items.length) return '<p class="muted" style="margin:10px 0">Chưa có yêu cầu. Con có thể gửi từ trang của mình.</p>';
  return items.map(r => `<article class="request"><div class="row request-row"><div><h3>Xin thêm ${r.minutes} phút</h3><span class="muted small-text">${escapeHtml(r.name)} · ${escapeHtml(r.day)}</span><p>“${escapeHtml(r.reason)}”</p></div><div class="request-actions">${actions && r.status === "pending" ? `<button class="small" data-decision="${r.id}" data-approve="true">Duyệt</button><button class="ghost small" data-decision="${r.id}" data-approve="false">Từ chối</button>` : statusBadge(r.status)}</div></div></article>`).join("");
}
function render() {
  if (!overview) return;
  const {devices, requests, week} = overview;
  const pending = requests.filter(r => r.status === "pending");
  $("#request-count").textContent = pending.length;
  document.querySelectorAll("[data-page]").forEach(b => b.classList.toggle("selected", b.dataset.page === page));
  if (page === "overview") {
    $("#view").innerHTML = `<section class="heading row"><div><div class="eyebrow">Mỗi ngày, một chút cân bằng</div><h1>Hôm nay của gia đình</h1><p>Theo dõi thời gian và đồng hành cùng con.</p></div><button data-add>＋ Thêm thiết bị</button></section>
    <div class="note">Bản demo kết nối: thời gian do nút Bắt đầu / Tạm dừng ở trang của con tạo ra. Chưa đo ứng dụng hay khóa Windows.</div>
    <section class="stats" aria-label="Tổng quan hôm nay"><div class="stat"><div class="stat-label">Thời gian demo hôm nay</div><div class="stat-value">${duration(devices.reduce((s,d) => s+d.used_seconds,0))}</div><div class="stat-detail">Tổng của ${devices.length} thiết bị</div></div><div class="stat"><div class="stat-label">Thiết bị đang online</div><div class="stat-value">${devices.filter(d=>d.online).length}<span class="muted" style="font-size:17px"> / ${devices.length}</span></div><div class="stat-detail">Nhận heartbeat trong 15 giây gần nhất</div></div><div class="stat"><div class="stat-label">Yêu cầu chờ duyệt</div><div class="stat-value">${pending.length}</div><div class="stat-detail">Một lời nhắn từ con</div></div></section>
    <div class="section-head row"><h2>Thiết bị của con</h2><span class="muted small-text">Tự cập nhật</span></div>
    ${devices.length ? `<div class="device-grid">${devices.map(d => {const limit=Math.min(86400,d.daily_seconds+d.bonus_seconds);return `<article class="card"><div class="device-head"><div class="device-icon" aria-hidden="true">▱</div><div><h3>${escapeHtml(d.name)}</h3><div class="muted small-text">Agent demo · Windows / Python</div></div><span class="badge ${d.online?"online":""}"><span class="dot"></span>${d.online?"Online":"Offline"}</span></div><div class="row small-text"><span class="muted">Đã dùng <strong style="color:var(--ink)">${duration(d.used_seconds)}</strong></span><strong>${duration(limit)}</strong></div><div class="meter" role="progressbar" aria-label="Thời gian đã dùng" aria-valuenow="${Math.min(d.used_seconds,limit)}" aria-valuemin="0" aria-valuemax="${limit}"><span style="width:${Math.min(100,100*d.used_seconds/limit)}%"></span></div><div class="row small-text"><span class="muted">Còn lại hôm nay</span><span style="color:var(--accent);font-weight:650">${duration(Math.max(0,limit-d.used_seconds))}</span></div><div class="card-footer"><span class="muted small-text">${d.bonus_seconds ? `Đã cộng ${duration(d.bonus_seconds)}` : "Giới hạn theo ngày"}</span><button class="secondary small" data-policy="${d.id}">Đổi giới hạn</button></div></article>`;}).join("")}</div>` : `<div class="empty"><div class="empty-symbol" aria-hidden="true">⌁</div><h3>Bắt đầu với một thiết bị</h3><p>Thêm máy của con và dùng mã ghép đôi để kết nối agent với gia đình.</p><button data-add>＋ Thêm thiết bị đầu tiên</button></div>`}
    <div class="section-head row"><h2>Lời nhắn từ con</h2><button class="ghost small" data-goto="requests">Xem tất cả →</button></div><section class="card">${requestMarkup(pending.slice(0,3))}</section>`;
  } else if (page === "requests") {
    $("#view").innerHTML = `<section class="heading"><div class="eyebrow">Lắng nghe và thỏa thuận</div><h1>Yêu cầu từ con</h1><p>Duyệt thêm thời gian cho riêng hôm nay, theo giờ Việt Nam.</p></section><section class="card">${requestMarkup(requests)}</section>`;
  } else {
    const total = week.reduce((s,d)=>s+d.seconds,0), max = Math.max(60,...week.map(d=>d.seconds));
    $("#view").innerHTML = `<section class="heading"><div class="eyebrow">Nhìn lại cùng con</div><h1>Báo cáo 7 ngày</h1><p>Số liệu thực nhận từ bộ đếm demo của các agent.</p></section><div class="report"><section class="card"><div class="row"><h2 style="margin:0">Thời gian mỗi ngày</h2><span class="badge">UTC+7</span></div><div class="chart" aria-label="Biểu đồ thời gian 7 ngày">${week.map(d=>`<div class="bar-group"><span class="bar-value">${duration(d.seconds)}</span><div class="bar-track"><div class="bar-fill" style="height:${100*d.seconds/max}%"></div></div><span class="bar-label">${d.day.slice(8)}/${d.day.slice(5,7)}</span></div>`).join("")}</div></section><section class="card"><div class="stat-label">Tổng thời gian 7 ngày</div><div class="stat-value">${duration(total)}</div><p class="muted small-text">Chỉ gồm thời gian khi bộ đếm demo đang chạy. Ngày chưa sử dụng có giá trị 0.</p><hr style="border:0;border-top:1px solid var(--line);margin:25px 0"><strong class="small-text">Minh bạch với con</strong><p class="muted small-text" style="margin-top:8px">Không chụp màn hình hoặc đọc tin nhắn. Đây chưa phải báo cáo sử dụng từng ứng dụng.</p></section></div>`;
  }
}
async function refresh() {
  if (refreshing || !sessionInfo?.authenticated) return;
  refreshing = true;
  try {
    overview = await api("/api/parent/overview");
    $("#connection").className = "badge online";
    $("#connection").innerHTML = '<span class="dot"></span>Đã kết nối';
    render();
  } catch (error) {
    $("#connection").className = "badge error";
    $("#connection").textContent = "Mất kết nối · đang giữ số liệu cũ";
    if (error.status === 401) { sessionInfo.authenticated=false; await loadSession(); }
  } finally { refreshing=false; }
}
async function loadSession() {
  try {
    sessionInfo = await api("/api/session"); csrf=sessionInfo.csrf || "";
    $("#auth").hidden = sessionInfo.authenticated; $("#app").hidden = !sessionInfo.authenticated;
    $("#auth-title").textContent = sessionInfo.setup_required ? "Chào gia đình mình!" : "Chào mừng trở lại";
    $("#auth-description").textContent = sessionInfo.setup_required ? "Tạo mật khẩu phụ huynh để bắt đầu. Hãy nhớ mật khẩu này cho lần mở sau." : "Đăng nhập để xem thời gian và duyệt yêu cầu của con.";
    $("#auth-submit").textContent = sessionInfo.setup_required ? "Tạo tài khoản phụ huynh" : "Đăng nhập";
    $("#password").autocomplete = sessionInfo.setup_required ? "new-password" : "current-password";
    $("#auth-submit").disabled=false;
    if(sessionInfo.authenticated) await refresh();
  } catch(error) { $("#auth-title").textContent="Chưa kết nối được server"; $("#auth-error").textContent=error.message; }
}
$("#auth-form").addEventListener("submit", async event => {
  event.preventDefault(); const button=$("#auth-submit"); button.disabled=true; $("#auth-error").textContent="";
  try { sessionInfo=await api(sessionInfo.setup_required?"/api/setup":"/api/login","POST",{password:$("#password").value}); csrf=sessionInfo.csrf; $("#password").value=""; await loadSession(); }
  catch(error){$("#auth-error").textContent=error.message;} finally{button.disabled=false;}
});
$("#logout").addEventListener("click",async()=>{try{await api("/api/logout","POST",{});await loadSession();}catch(e){toast(e.message);}});
document.addEventListener("click", async event => {
  const target=event.target.closest("button"); if(!target)return;
  if(target.hasAttribute("data-close"))target.closest("dialog").close();
  if(target.dataset.page||target.dataset.goto){page=target.dataset.page||target.dataset.goto;render();}
  if(target.hasAttribute("data-add")){$("#pair-form").hidden=false;$("#pair-result").hidden=true;$("#pair-form").reset();$("#pair-error").textContent="";$("#pair-dialog").showModal();}
  if(target.dataset.policy){const device=overview.devices.find(d=>d.id===target.dataset.policy);policyDevice=device.id;$("#policy-device").textContent=device.name;$("#daily-minutes").value=device.daily_seconds/60;$("#policy-error").textContent="";$("#policy-dialog").showModal();}
  if(target.dataset.decision){target.disabled=true;try{await api(`/api/parent/requests/${target.dataset.decision}/decision`,"POST",{approved:target.dataset.approve==="true"});toast(target.dataset.approve==="true"?"Đã duyệt thêm thời gian cho con.":"Đã từ chối yêu cầu.");await refresh();}catch(e){toast(e.message);}finally{target.disabled=false;}}
});
$("#pair-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{const result=await api("/api/parent/pair-codes","POST",{name:$("#device-name").value});$("#pair-code").textContent=result.code;$("#pair-form").hidden=true;$("#pair-result").hidden=false;}catch(e){$("#pair-error").textContent=e.message;}finally{button.disabled=false;}});
$("#policy-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{await api(`/api/parent/devices/${policyDevice}/policy`,"PUT",{daily_minutes:Number($("#daily-minutes").value)});$("#policy-dialog").close();toast("Đã lưu giới hạn. Agent sẽ nhận ở lần đồng bộ tiếp theo.");await refresh();}catch(e){$("#policy-error").textContent=e.message;}finally{button.disabled=false;}});
loadSession(); setInterval(refresh,2000);
