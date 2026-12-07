"use strict";
let webDevice="";
const webCategories={education:"Giáo dục",entertainment:"Giải trí",social:"Mạng xã hội",games:"Trò chơi",age_inappropriate:"Chưa phù hợp tuổi",uncategorized:"Chưa phân loại"};
function renderWeb(data){
 return `<section class="heading"><div class="eyebrow">Không gian trực tuyến</div><h1>Lọc web</h1><p>Cho phép hoặc chặn tên miền, kể cả tên miền phụ. Không đọc nội dung HTTPS.</p></section><div class="note">Lọc có hiệu lực với truy vấn đi qua DNS proxy của agent. Cần cấu hình DNS trên máy con theo hướng dẫn; VPN, DNS riêng của trình duyệt hoặc cache có thể bỏ qua bộ lọc.</div><section class="device-grid">${data.devices.filter(d=>d.measurement_mode==="windows").map(d=>`<article class="card"><h3>${escapeHtml(d.name)}</h3><p>${d.web_policy?.enabled?"Quy tắc lọc đang bật":"Quy tắc lọc đang tắt"}</p><p class="muted small-text">${d.dns_status?.running?`Proxy đang chạy · cổng ${d.dns_status.port}`:escapeHtml(d.dns_status?.error||"Chưa nhận trạng thái proxy")}</p><button class="secondary" data-web-device="${d.id}">Cấu hình lọc web</button></article>`).join("")||'<section class="card">Chưa có hồ sơ Windows.</section>'}</section>`;
}
const domainLines=value=>value.split(/[\n,]+/).map(s=>s.trim()).filter(Boolean);
document.addEventListener("click",event=>{
 const button=event.target.closest("[data-web-device]");if(!button)return;
 const d=overview.devices.find(d=>d.id===button.dataset.webDevice);webDevice=d.id;
 const p=d.web_policy||{};
 $("#web-device-name").textContent=d.name;$("#web-enabled").checked=!!p.enabled;$("#web-default").value=p.default_action||"allow";
 $("#web-allow").value=(p.allow_domains||[]).join("\n");$("#web-block").value=(p.block_domains||[]).join("\n");
 $("#web-safe").checked=!!p.safe_search;$("#web-youtube").checked=!!p.youtube_restricted;
 $("#web-categories").innerHTML=Object.entries(webCategories).map(([key,label])=>{const rule=(p.categories||[]).find(c=>c.category===key)||{action:"block",domains:[]};return `<fieldset class="schedule-window" data-category="${key}"><legend>${label}</legend><label>Quy tắc<select data-action>${[["block","Chặn"],["schedule","Chỉ trong lịch bên dưới"],["allow","Cho phép"]].map(([v,l])=>`<option value="${v}" ${rule.action===v?"selected":""}>${l}</option>`).join("")}</select></label><label>Tên miền trong danh mục<textarea data-domains rows="3" placeholder="Mỗi dòng một tên miền">${escapeHtml(rule.domains.join("\n"))}</textarea></label></fieldset>`;}).join("");
 fillWindows($("#web-windows"),p.limited_schedule);$("#web-error").textContent="";$("#web-dialog").showModal();
});
$("#web-form").addEventListener("submit",async event=>{
 event.preventDefault();const button=event.submitter;button.disabled=true;$("#web-error").textContent="";
 try{
  const categories=[...document.querySelectorAll("[data-category]")].map(row=>({category:row.dataset.category,action:row.querySelector("[data-action]").value,domains:domainLines(row.querySelector("[data-domains]").value)}));
  const policy={enabled:$("#web-enabled").checked,default_action:$("#web-default").value,allow_domains:domainLines($("#web-allow").value),block_domains:domainLines($("#web-block").value),categories,limited_schedule:readSchedule($("#web-windows"),categories.some(c=>c.action==="schedule")),safe_search:true,youtube_restricted:$("#web-youtube").checked};
  await api(`/api/parent/devices/${webDevice}/web-policy`,"PUT",policy);$("#web-dialog").close();toast("Đã lưu quy tắc lọc web.");await refresh();
 }catch(error){$("#web-error").textContent=error.message;}finally{button.disabled=false;}
});
