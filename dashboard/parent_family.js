"use strict";
let familyDevice="";
const exceptionIds={};
function familyLimits(policy){
 return Object.entries(policy?.group_limits||{}).map(([k,v])=>`${categoryText[k]}: ${v} phút`).join(" · ")||"Chưa đặt hạn mức nhóm";
}
function renderFamily(data){
 const devices=data.devices.filter(d=>d.measurement_mode==="windows");
 return `<section class="heading"><div class="eyebrow">Cùng con thỏa thuận</div><h1>Hồ sơ & Độ tuổi</h1><p>Hạn mức theo từng máy. Các mẫu dưới đây phục vụ đồ án và có thể chỉnh lại.</p></section>
 <p><button class="secondary" data-add-viewer>Tạo tài khoản xem báo cáo cho con</button></p>
 ${(data.children||[]).map(child=>`<div class="row wrap"><strong>${escapeHtml(child.name)}</strong><button class="ghost small" data-erase="${escapeHtml(child.id)}">Xóa toàn bộ dữ liệu của con tôi</button></div>`).join("")}
 <div class="note">Mẫu độ tuổi thay tổng hạn mức ngày và hạn mức nhóm. Lịch, chặn app và lọc web được cấu hình ở các mục tương ứng. Cần phân nhóm ứng dụng trong Ứng dụng & Lịch để hạn mức nhóm có ý nghĩa.</div>
 ${devices.map(d=>`<section class="card" style="margin-bottom:20px"><div class="row wrap"><h2>${escapeHtml(d.family_policy?.child_name||d.name)}</h2><button class="secondary small" data-family="${d.id}">Sửa hồ sơ & hạn mức nhóm</button></div><p class="muted">${escapeHtml(d.name)} · ${duration(d.daily_seconds)}/ngày · Nhóm tuổi: ${escapeHtml(d.family_policy?.age_band||"custom")}</p><p>${escapeHtml(familyLimits(d.family_policy))}</p><div class="preset-grid">
 ${[["6-8","Chặt chẽ",75,"Game 0 phút · Giải trí 15 phút"],["9-11","Cân bằng",120,"Game 60 phút · Giải trí 60 phút"],["12-14","Nới dần",180,"Game 90 phút · Giải trí 90 phút"]].map(([band,title,minutes,description])=>`<article class="preset"><span class="eyebrow">${band} tuổi</span><h3>${title}</h3><p>${minutes} phút/ngày</p><p class="muted small-text">${description}</p><button class="secondary small" data-preset="${band}" data-device="${d.id}">Áp dụng mẫu ${band}</button></article>`).join("")}</div><p class="small-text">Minh bạch: ${d.transparency?.acknowledged?`con đã xác nhận đọc giải thích (${localTime(d.transparency.at)}).`:"chưa có xác nhận đọc giải thích từ con."}</p></section>`).join("")||'<section class="card"><p>Ghép một hồ sơ Windows để thiết lập quy tắc.</p></section>'}`;
}
function renderExceptions(d){
 const paused=d.exceptions?.break_until>Date.now()/1000;
 return `<hr class="divider"><p class="small-text">${paused?`Tạm dừng tính giờ đến ${localTime(d.exceptions.break_until)}.`:"Đang tính giờ bình thường."} ${d.exceptions?.suspend_day===overview.day?"Đang bỏ hạn mức thời lượng hôm nay.":""}</p><div class="form-actions wrap" style="justify-content:flex-start"><button class="secondary small" data-exception="break" data-device="${d.id}">Tạm dừng tính giờ 15 phút</button><button class="secondary small" data-exception="suspend" data-device="${d.id}">Bỏ hạn mức hôm nay</button><button class="ghost small" data-exception="resume" data-device="${d.id}">Kết thúc ngoại lệ</button></div>`;
}
document.addEventListener("click",async event=>{
 const b=event.target.closest("button");if(!b)return;
 if(b.hasAttribute("data-add-viewer")){
  $("#viewer-form").reset();
  $("#viewer-child").replaceChildren();
  $("#viewer-error").textContent="";
  $("#viewer-dialog").showModal();
  htmx.trigger("#viewer-child","loadChildren");
 }
 if(b.dataset.family){
  familyDevice=b.dataset.family;const d=overview.devices.find(x=>x.id===familyDevice),p=d.family_policy||{};
  $("#family-name").value=p.child_name||"";$("#family-age").value=p.age_band||"custom";
  for(const k of Object.keys(categoryText))$("#group-"+k).value=p.group_limits?.[k]??"";
  $("#family-error").textContent="";$("#family-dialog").showModal();
 }
 if(b.dataset.erase){
  if(!confirm("Xóa dữ liệu của hồ sơ này trên server và gửi lệnh xóa cache cho mọi máy của con? Dữ liệu không thể khôi phục."))return;
  b.disabled=true;try{const result=await api(`/api/parent/children/${b.dataset.erase}/data`,"DELETE",{});toast(`Đã xóa trên server; ${result.devices_pending} thiết bị sẽ xóa cache trước khi đồng bộ.`);await refresh();}catch(e){toast(e.message);}finally{b.disabled=false;}
 }
 if(b.dataset.preset){b.disabled=true;try{await api(`/api/parent/devices/${b.dataset.device}/preset`,"POST",{age_band:b.dataset.preset});toast("Đã áp dụng tổng giờ/ngày và hạn mức nhóm của mẫu.");await refresh();}catch(e){toast(e.message);}finally{b.disabled=false;}}
 if(b.dataset.exception){
  const key=b.dataset.device+":"+b.dataset.exception;exceptionIds[key]||=crypto.randomUUID();b.disabled=true;
  try{await api(`/api/parent/devices/${b.dataset.device}/exceptions`,"POST",{id:exceptionIds[key],action:b.dataset.exception});delete exceptionIds[key];toast("Đã lưu. Agent nhận khi có kết nối.");await refresh();}catch(e){toast(e.message);}finally{b.disabled=false;}
 }
});
$("#family-form").addEventListener("submit",async event=>{
 event.preventDefault();const b=event.submitter;b.disabled=true;
 try{
  const limits={};for(const k of Object.keys(categoryText)){const v=$("#group-"+k).value;if(v!=="")limits[k]=Number(v);}
  await api(`/api/parent/devices/${familyDevice}/family`,"PUT",{child_name:$("#family-name").value,age_band:$("#family-age").value,group_limits:limits});
  $("#family-dialog").close();toast("Đã lưu hồ sơ và hạn mức nhóm.");await refresh();
 }catch(e){$("#family-error").textContent=e.message;}finally{b.disabled=false;}
});
$("#viewer-form").addEventListener("submit",async event=>{
 event.preventDefault();
 const button=event.submitter;
 button.disabled=true;
 try {
  await api(`/api/parent/children/${encodeURIComponent($("#viewer-child").value)}/viewer`, "POST",
   {username:$("#viewer-name").value,password:$("#viewer-password").value});
  $("#viewer-dialog").close();
  toast("Đã tạo tài khoản. Con có thể đăng nhập để xem báo cáo của mình.");
 } catch(error) {
  $("#viewer-error").textContent=error.message;
 } finally {
  button.disabled=false;
 }
});
$("#viewer-dialog").addEventListener("close",()=>$("#viewer-form").reset());
