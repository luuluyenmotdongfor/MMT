"use strict";
let scheduleDevice="", appEditing=null;

function defaultAppCategory(name){
  const n=String(name||"").toLowerCase();
  if(/^(msedge|chrome|firefox|brave|opera|coccoc|browser)\.exe$/.test(n))return "browser";
  if(/^(code|antigravity|antigravity ide|devenv|pycharm.*|idea.*|python|pythonw|py|powershell|pwsh|windowsterminal|wt|winword|excel|powerpnt|onenote|notion|anki|geogebra|zoom|teams|ms-teams)\.exe$/.test(n))return "study";
  if(/^(riot client.*|league.*|valorant.*|steam.*|epicgameslauncher|roblox.*|minecraft.*|genshin.*|garena.*)\.exe$/.test(n))return "game";
  if(/^(spotify|vlc|discord|netflix|tiktok|zalo|messenger)\.exe$/.test(n))return "entertainment";
  return "other";
}
function appCategory(app){
  return app?.rule?.category||defaultAppCategory(app?.name);
}

function renderApplications(data){
  const devices=data.devices.filter(d=>d.measurement_mode==="windows"), apps=data.applications||[];
  return `<section class="heading"><div class="eyebrow">Đúng lúc, đúng ứng dụng</div><h1>Ứng dụng & Lịch sử dụng</h1><p>Đặt lịch cho máy và quy tắc riêng cho từng ứng dụng. Giờ Việt Nam (UTC+7).</p></section>
  <div class="note">Ứng dụng mới mặc định được phép. Agent ghi nhận tên file chạy và thời gian ở phía trước; không ghi tên tài liệu, nội dung gõ hay URL. Muốn thêm app, mở và dùng app đó vài giây trên máy con.</div>
  <section class="device-grid">${devices.map(d=>`<article class="card"><h3>${escapeHtml(d.name)}</h3><p class="muted small-text">${escapeHtml(scheduleText(d.schedule_policy))}</p><button class="secondary small" data-schedule="${d.id}">Chỉnh lịch dùng máy</button></article>`).join("")||'<div class="card">Chưa có thiết bị Windows.</div>'}</section>
  <div class="section-head"><h2>Ứng dụng đã ghi nhận</h2></div><section class="card">${apps.length?apps.map(a=>`<article class="app-row"><div class="row wrap"><div><h3>${escapeHtml(a.rule?.label||a.name)}</h3><span class="muted small-text">${escapeHtml(a.device_name)} · ${categoryText[appCategory(a)]}${a.rule?.category?"":" (gợi ý)"}</span></div><span class="badge">${duration(a.used_seconds)} hôm nay</span></div><p class="small-text" style="margin:12px 0">${a.protected_reason?escapeHtml(a.protected_reason):!a.rule?.enabled?"Chưa bật hạn chế":a.rule.blocked?"Chặn ứng dụng sau cảnh báo":`${a.rule.daily_minutes?`${a.rule.daily_minutes} phút/ngày · `:""}${escapeHtml(scheduleText(a.rule.schedule))}`}</p><details><summary class="small-text">Nhận diện ứng dụng</summary><p class="app-path"></p><p class="app-path">SHA-256: ${escapeHtml(a.app_id)}</p><p class="muted small-text">Chưa xác minh chữ ký nhà phát hành. Bản cập nhật làm đổi file sẽ có mã mới; cần đặt lại quy tắc.</p></details><button class="secondary small" data-app-rule="${a.app_id}" data-device="${a.device_id}">Chỉnh quy tắc</button></article>`).join(""):'<p class="muted">Chưa ghi nhận ứng dụng. Agent Windows sẽ gửi danh sách ở lần đồng bộ tiếp theo sau khi con dùng app.</p>'}</section>`;
}

function renderAppReport(apps){
  const rows=[...apps].filter(a=>a.week_seconds>0).sort((a,b)=>b.week_seconds-a.week_seconds), groups={};
  for(const a of rows){const group=appCategory(a);groups[group]=(groups[group]||0)+a.week_seconds;}
  const total=rows.reduce((sum,a)=>sum+a.week_seconds,0);
  return `<div class="section-head"><h2>Ứng dụng trong 7 ngày</h2></div><section class="card"><p class="muted small-text">Chỉ tính app ở phía trước trong các khoảng đang hoạt động. Tổng có thể thấp hơn thời gian dùng máy vì lúc chuyển app hoặc không đọc được danh tính.</p>${rows.length?`<div class="table-scroll"><table class="app-report"><thead><tr><th>Ứng dụng</th><th>Thiết bị</th><th>Nhóm</th><th>Thời gian</th></tr></thead><tbody>${rows.map(a=>`<tr><td>${escapeHtml(a.rule?.label||a.name)}</td><td>${escapeHtml(a.device_name)}</td><td>${categoryText[appCategory(a)]}</td><td>${duration(a.week_seconds)}</td></tr>`).join("")}</tbody></table></div><h3 style="margin-top:24px">Phân bổ theo nhóm hiện tại</h3><p class="muted small-text">Các ứng dụng quen thuộc được gợi ý nhóm tự động; phụ huynh có thể đổi lại nhóm bất kỳ trong <strong>Ứng dụng & Lịch → Chỉnh quy tắc</strong> (cần bấm Lưu quy tắc để áp dụng hạn mức nhóm trên agent).</p>${Object.entries(groups).map(([group,seconds])=>`<div class="row small-text"><span>${categoryText[group]}</span><span>${Math.round(seconds*100/total)}% · ${duration(seconds)}</span></div><div class="meter"><span style="width:${seconds*100/total}%"></span></div>`).join("")}`:'<p class="muted">Chưa có thời lượng ứng dụng.</p>'}</section>`;
}

function addWindow(container, value={days:[0,1,2,3,4,5,6],start:360,end:1260}){
  if(container.children.length>=14){toast("Tối đa 14 khung giờ.");return;}
  const row=document.createElement("div"), allDay=value.start===0&&value.end===1440;
  row.className="schedule-window";
  row.innerHTML=`<div class="day-checks">${dayText.map((day,i)=>`<label class="check"><input type="checkbox" data-day="${i}" ${value.days.includes(i)?"checked":""}>${day}</label>`).join("")}</div><div class="time-fields"><label>Bắt đầu<input type="time" data-start value="${minuteText(value.start)}"></label><label>Kết thúc<input type="time" data-end value="${minuteText(value.end===1440?0:value.end)}"></label><button class="ghost small" type="button" data-remove-window>Bỏ khung</button></div><label class="check"><input type="checkbox" data-all-day ${allDay?"checked":""}>Cả ngày</label>`;
  container.append(row);
}

function fillWindows(container, schedule){
  container.replaceChildren();
  const windows=schedule?.windows?.length?schedule.windows:[{days:[0,1,2,3,4,5,6],start:360,end:1260}];
  for(const window of windows)addWindow(container,window);
}

function readSchedule(container, enabled){
  const windows=[];
  for(const row of container.querySelectorAll(".schedule-window")){
    const days=[...row.querySelectorAll("[data-day]:checked")].map(input=>Number(input.dataset.day));
    const full=row.querySelector("[data-all-day]").checked;
    const parse=value=>{if(!/^\d{2}:\d{2}$/.test(value))throw new Error("Nhập đủ giờ bắt đầu và kết thúc.");const [h,m]=value.split(":").map(Number);return h*60+m;};
    const start=full?0:parse(row.querySelector("[data-start]").value);
    const rawEnd=full?1440:parse(row.querySelector("[data-end]").value);
    const end=rawEnd===0&&start>0?1440:rawEnd;
    if(!days.length)throw new Error("Mỗi khung giờ cần chọn ít nhất một ngày.");
    if(start===end)throw new Error("Giờ bắt đầu trùng giờ kết thúc. Chọn Cả ngày nếu cần.");
    windows.push({days,start,end});
  }
  if(enabled&&!windows.length)throw new Error("Thêm ít nhất một khung giờ được phép.");
  return {enabled,windows};
}

function fillDeviceMatrix(schedule){
  const rows=schedule?.matrix||Array.from({length:7},(_,day)=>Array.from({length:48},(_,slot)=>{
    const minute=slot*30;
    return (schedule?.windows||[]).some(w=>w.start<w.end
      ? w.days.includes(day)&&minute>=w.start&&minute<w.end
      : (w.days.includes(day)&&minute>=w.start||w.days.includes((day+6)%7)&&minute<w.end));
  }).map(Number).join(""));
  const matrix=$("#device-matrix");
  matrix.innerHTML=`<div class="matrix-times"><span></span>${Array.from({length:48},(_,i)=>`<span>${i%4===0?minuteText(i*30):""}</span>`).join("")}</div>${rows.map((row,day)=>`<div class="matrix-row"><strong>${dayText[day]}</strong>${[...row].map((bit,slot)=>`<button type="button" class="matrix-cell ${bit==="1"?"selected":""}" data-slot="${day}-${slot}" aria-label="${dayText[day]} ${minuteText(slot*30)}" aria-pressed="${bit==="1"}"></button>`).join("")}</div>`).join("")}`;
}

function readDeviceMatrix(){
  const cells=[...$("#device-matrix").querySelectorAll("[data-slot]")];
  const matrix=Array.from({length:7},()=>Array(48).fill("0"));
  for(const cell of cells){const [day,slot]=cell.dataset.slot.split("-").map(Number);matrix[day][slot]=cell.classList.contains("selected")?"1":"0";}
  return {enabled:$("#schedule-enabled").checked,matrix:matrix.map(row=>row.join("")),windows:[]};
}

document.addEventListener("click",event=>{
  const button=event.target.closest("button");if(!button)return;
  if(button.dataset.addWindow)addWindow($("#"+button.dataset.addWindow));
  if(button.hasAttribute("data-remove-window"))button.closest(".schedule-window").remove();
  if(button.hasAttribute("data-slot")){const on=button.classList.toggle("selected");button.setAttribute("aria-pressed",String(on));if(on)$("#schedule-enabled").checked=true;}
  if(button.dataset.schedule){
    const device=overview.devices.find(d=>d.id===button.dataset.schedule);scheduleDevice=device.id;
    $("#schedule-device").textContent=device.name;$("#schedule-enabled").checked=!!device.schedule_policy?.enabled;
    $("#schedule-error").textContent="";fillDeviceMatrix(device.schedule_policy);$("#schedule-dialog").showModal();
  }
  if(button.dataset.appRule){
    const app=overview.applications.find(a=>a.app_id===button.dataset.appRule&&a.device_id===button.dataset.device);appEditing=app;
    const rule=app.rule||{};
    $("#app-rule-device").textContent=app.device_name+" · "+app.name;
    $("#app-label").value=(rule.label||app.name).slice(0,80);$("#app-category").value=appCategory(app);
    $("#app-rule-enabled").disabled=!!app.protected_reason;$("#app-rule-enabled").checked=!!rule.enabled&&!app.protected_reason;
    $("#app-protected").textContent=app.protected_reason;$("#app-blocked").checked=!!rule.blocked;
    $("#app-daily-minutes").value=rule.daily_minutes??"";$("#app-schedule-enabled").checked=!!rule.schedule?.enabled;
    fillWindows($("#app-windows"),rule.schedule);$("#app-rule-error").textContent="";$("#app-rule-dialog").showModal();
  }
});

$("#schedule-form").addEventListener("submit",async event=>{
  event.preventDefault();event.submitter.disabled=true;$("#schedule-error").textContent="";
  try{const schedule=readDeviceMatrix();if(schedule.enabled&&!schedule.matrix.some(row=>row.includes("1")))throw new Error("Chọn ít nhất một ô được phép.");await api(`/api/parent/devices/${scheduleDevice}/schedule`,"PUT",schedule);$("#schedule-dialog").close();toast("Đã lưu lịch dùng máy; agent nhận sau nhịp đồng bộ.");await refresh();}
  catch(error){$("#schedule-error").textContent=error.message;}finally{event.submitter.disabled=false;}
});
$("#app-rule-form").addEventListener("submit",async event=>{
  event.preventDefault();event.submitter.disabled=true;$("#app-rule-error").textContent="";
  try{const value=$("#app-daily-minutes").value;const rule={label:$("#app-label").value,category:$("#app-category").value,enabled:$("#app-rule-enabled").checked,blocked:$("#app-blocked").checked,daily_minutes:value===""?null:Number(value),schedule:readSchedule($("#app-windows"),$("#app-schedule-enabled").checked)};
    await api(`/api/parent/devices/${appEditing.device_id}/apps/${appEditing.app_id}`,"PUT",rule);$("#app-rule-dialog").close();toast("Đã lưu quy tắc ứng dụng.");await refresh();}
  catch(error){$("#app-rule-error").textContent=error.message;}finally{event.submitter.disabled=false;}
});
