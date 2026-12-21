"use strict";
let childState, loading=false, uninstalling=false, lastAuditJson="", lastAppsJson="";
function renderChildAppCard(a){
  return `<article class="request"><div class="row wrap"><strong>${escapeHtml(a.rule?.label||a.name)}</strong><span class="badge">${duration(a.used_seconds)} hôm nay</span></div><p class="small-text">${escapeHtml(a.granted?"Phụ huynh đang cho phép tạm thời":a.restriction||"Được dùng theo quy tắc hiện tại")}</p><p class="muted small-text">${escapeHtml(scheduleText(a.rule?.enabled?a.rule.schedule:null))}${a.rule?.enabled&&a.rule.daily_minutes?` · ${a.rule.daily_minutes} phút/ngày`:""}</p></article>`;
}
async function refreshChild(){
  if(loading)return;loading=true;
  try{
    childState=await api("/api/state");csrf=childState.csrf;
    const s=childState;
    const windows=s.measurement_mode==="windows";
    $("#child-mode").textContent=windows?"Đo hoạt động Windows · tự động":"Bộ đếm demo · điều khiển bằng nút";
    $("#pair-section").hidden=s.paired;$("#child-app").hidden=!s.paired;
    $("#child-connection").className=`badge ${s.online?"online":""}`;
    $("#child-connection").textContent=s.paired?(s.online?"● Đã kết nối phụ huynh":"○ Chưa kết nối server"):"Agent sẵn sàng ghép đôi";
    if(s.paired){
      $("#counter-note").textContent=windows?`Tự đếm trong phiên Windows hiện tại. Sau ${s.idle_threshold} giây không thao tác sẽ tạm dừng; khóa màn hình cũng tạm dừng. Khi bật khóa tự động, con có 60 giây để lưu bài khi hết hạn mức; ngoài lịch cho phép sẽ khóa trong 5 giây.`:"Bộ đếm demo để thử đồ án. Chỉ tính giờ khi con bấm Bắt đầu; chưa đo ứng dụng hoặc khóa máy Windows.";
      $("#child-name").textContent=`${s.family_policy?.child_name||s.name} · ${s.day.split("-").reverse().join("/")}`;
      $("#remaining").textContent=s.quota_suspended?"Hôm nay tự chủ":clock(s.remaining_seconds);
      $("#time-ring").style.setProperty("--progress",`${100*Math.min(1,s.used_seconds/s.limit_seconds)}%`);
      $("#usage-text").textContent=`Con đã dùng ${duration(s.used_seconds)} trong ${duration(s.limit_seconds)} được phép${s.bonus_seconds?`, gồm ${duration(s.bonus_seconds)} được cộng thêm`:""}.`;
      $("#timer-status").textContent=windows?(activityText[s.activity_state]||s.activity_state):(s.active?"Đang tính giờ demo":s.remaining_seconds?"Đang tạm dừng":"Đã hết giờ demo");
      $("#timer-status").className=`badge ${s.active?"online":""}`;
      $("#timer-toggle").textContent=s.active?"Tạm dừng demo":"Bắt đầu demo";
      $("#timer-toggle").disabled=!s.remaining_seconds;
      $("#timer-toggle").hidden=windows;
      $("#auto-status").hidden=!windows;
      $("#auto-status").textContent=windows?`Tự động ghi nhận · ${s.idle_seconds===null?"đang kiểm tra phiên":`${Math.floor(s.idle_seconds)} giây từ thao tác cuối`}. Xem video không chạm chuột/bàn phím cũng có thể được tính là nghỉ.`:"";
      $("#time-warning").hidden=s.remaining_seconds>600||s.quota_suspended;
      $("#time-warning").textContent=windows?(s.remaining_seconds?"Sắp hết hạn mức hôm nay. Con có thể xin thêm giờ ở bên dưới.":"Đã hết hạn mức. Xem trạng thái nhắc nghỉ và khóa ở bên dưới; con có thể xin thêm giờ."):(s.remaining_seconds?"Sắp hết thời gian demo. Con có thể xin thêm giờ ở bên dưới.":"Đồng hồ demo đã dừng. Con có thể xin thêm giờ; máy Windows vẫn dùng bình thường.");
      $("#control-card").hidden=!windows;
      $("#control-policy").textContent=s.quota_suspended?"Đang bỏ hạn mức thời lượng hôm nay; chặn app và lịch vẫn áp dụng.":s.lock_on_limit?"Khóa khi hết hạn mức: đang bật.":"Khóa khi hết hạn mức: đang tắt.";
      $("#control-status").textContent=s.break_until?`Phụ huynh tạm dừng tính giờ và thực thi tự động đến ${localTime(s.break_until)}.`:(s.control?.status||"Chưa có trạng thái.");
      $("#control-countdown").textContent=s.control?.countdown!=null?`Hãy lưu bài · còn ${s.control.countdown} giây trước khi ${s.control.reason==="app"?"đóng ứng dụng":"khóa màn hình"}.`:"";
      $("#control-history").innerHTML=(s.control_history||[]).map(c=>`<article class="request"><div class="row"><strong class="small-text">${({quota:"Hết hạn mức",schedule:"Lịch dùng máy",app:"Quy tắc ứng dụng",remote:"Lệnh phụ huynh"})[c.kind]||"Điều khiển"}</strong>${controlBadge(c.status)}</div><p class="small-text">${escapeHtml(c.detail)}</p><span class="muted small-text">${localTime(c.updated)}</span></article>`).join("");
      $("#sync-error").textContent=[s.offline_expired?"Đã mất liên lạc quá 72 giờ: các giới hạn đang tạm ngừng. Hãy báo phụ huynh.":"",s.activity_error,s.applications?.error,s.error].filter(Boolean).join(" ");
      $("#dns-card").hidden=!windows;$("#dns-state").textContent=`Quy tắc: ${s.web_policy?.enabled?"bật":"tắt"}. Proxy: ${s.dns?.running?"đang chạy":"chưa chạy"}. ${s.dns_warning||s.dns?.error||"Chỉ lọc truy vấn đã đi qua proxy; chưa tự thay DNS Windows."}`;
      $("#child-apps-card").hidden=!windows;
      $("#child-device-schedule").textContent=`Lịch dùng máy: ${scheduleText(s.schedule_policy)} · UTC+7`;
      $("#child-foreground").textContent=s.applications?.foreground?`Ứng dụng phía trước: ${s.applications.foreground}`:"Chưa ghi nhận ứng dụng phía trước.";
      const apps=s.applications?.items||[];
      const appsJson=JSON.stringify(apps);
      if(appsJson!==lastAppsJson){
        const pastOpen=$("#child-app-list").querySelector?.("details.past-apps[open]")?" open":"";
        const activeApps=apps.filter(a=>(a.used_seconds||0)>0||a.rule?.enabled||a.restriction||a.granted).sort((a,b)=>(b.used_seconds||0)-(a.used_seconds||0));
        const pastApps=apps.filter(a=>!((a.used_seconds||0)>0||a.rule?.enabled||a.restriction||a.granted));
        const activeMarkup=activeApps.length?activeApps.map(renderChildAppCard).join(""):pastApps.length?'<p class="muted">Hôm nay con chưa dùng ứng dụng nào.</p>':'<p class="muted">Ứng dụng sẽ xuất hiện sau khi con mở và sử dụng.</p>';
        const pastMarkup=pastApps.length?`<details class="past-apps"${pastOpen}><summary>Xem thêm ${pastApps.length} ứng dụng đã dùng trước đây (0 giây hôm nay)</summary>${pastApps.map(renderChildAppCard).join("")}</details>`:"";
        $("#child-app-list").innerHTML=activeMarkup+pastMarkup;
        lastAppsJson=appsJson;
      }
      const options=(s.applications?.items||[]).filter(a=>!a.protected_reason).map(a=>`<option value="${a.app_id}">${escapeHtml(a.rule?.label||a.name)}</option>`).join("");
      if($("#request-app").innerHTML!==options){const selected=$("#request-app").value;$("#request-app").innerHTML=options;if((s.applications?.items||[]).some(a=>a.app_id===selected))$("#request-app").value=selected;}
      $("#child-week").innerHTML=`<table class="week-table"><thead><tr><th>Ngày (UTC+7)</th><th>Thời gian</th></tr></thead><tbody>${(s.week||[]).map(d=>`<tr><td>${escapeHtml(d.day)}</td><td>${duration(d.seconds)}</td></tr>`).join("")}</tbody></table>`;
      $("#child-week-apps").innerHTML=(s.applications?.items||[]).filter(a=>a.week_seconds).sort((a,b)=>b.week_seconds-a.week_seconds).map(a=>`<div class="row" style="padding:10px 0"><span>${escapeHtml(a.rule?.label||a.name)}</span><strong>${duration(a.week_seconds)}</strong></div>`).join("");
      const report=s.report||{};
      const childWeeks=(report.weeks||[]).length?childWeekChart(report.weeks.map(w=>({day:`${w.start} – ${w.end}`,seconds:w.seconds})),"Thời gian em dùng máy theo tuần"):"";
      $("#child-summary").innerHTML=`${childSummaryCards(report)}${childWeekChart(report.week||s.week)}${childWeeks}`;
      const auditJson=JSON.stringify(s.audit||[]);
      if(auditJson!==lastAuditJson){
        const openKeys=new Set([...($("#child-audit").querySelectorAll?.("details[open]")||[])].map(el=>el.dataset?.auditKey).filter(Boolean));
        $("#child-audit").innerHTML=childAudit(s.audit,openKeys);
        lastAuditJson=auditJson;
      }
      $("#transparency-state").textContent=s.transparency?.acknowledged?`Con đã xác nhận đọc bản giải thích ${s.transparency.version} lúc ${localTime(s.transparency.at)}.`:"Chưa ghi nhận xác nhận đọc giải thích từ con.";
      $("#acknowledge").textContent=s.transparency?.acknowledged?"Con muốn xem lại và trao đổi thêm":"Con đã đọc và hiểu giải thích";
      $("#activity-log-card").hidden=!windows;
      $("#activity-log").innerHTML=(s.activity_events||[]).map(e=>`<div class="row" style="padding:7px 0"><span class="small-text">${escapeHtml(activityText[e.state]||e.state)}</span><span class="muted small-text">${localTime(e.at)}</span></div>`).join("")||'<p class="muted small-text">Chưa có thay đổi trạng thái.</p>';
      $("#child-history").innerHTML=s.requests.length?s.requests.map(r=>`<article class="request"><div class="row"><strong>${r.kind==="web"?"Báo trang bị chặn nhầm":r.kind==="app"?`Mở ứng dụng trong ${r.minutes} phút`:`Thêm giờ dùng máy: ${r.minutes} phút`}</strong>${statusBadge(r.status)}</div><p class="small-text">${escapeHtml(r.reason)}</p><span class="muted small-text">${escapeHtml(r.day)}</span>${r.feedback?`<p>Bố mẹ nhắn: ${escapeHtml(r.feedback)}</p>`:""}</article>`).join(""):'<p class="muted">Lời nhắn và phản hồi của phụ huynh sẽ xuất hiện ở đây.</p>';
    }
  }catch(e){$("#child-connection").className="badge error";$("#child-connection").textContent="Mất kết nối agent";$("#sync-error").textContent=e.message;$("#child-pair-error").textContent=e.message;}
  finally{loading=false;}
}
$("#child-pair-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;$("#child-pair-error").textContent="";try{await api("/api/pair","POST",{code:$("#code").value.trim().toUpperCase(),child_acknowledged:$("#child-consent").checked});await refreshChild();toast("Đã kết nối với phụ huynh!");}catch(e){$("#child-pair-error").textContent=e.message;}finally{button.disabled=false;}});
$("#timer-toggle").addEventListener("click",async()=>{try{await api("/api/timer","POST",{active:!childState.active});await refreshChild();}catch(e){toast(e.message);}});
$("#extra-time-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;$("#request-error").textContent="";try{await api("/api/requests","POST",{minutes:Number($("#minutes").value),reason:$("#reason").value,kind:$("#request-kind").value,app_id:$("#request-kind").value==="app"?$("#request-app").value:null});$("#reason").value="";toast("Đã lưu lời nhắn. Agent sẽ gửi ở lần đồng bộ tiếp theo.");await refreshChild();}catch(e){$("#request-error").textContent=e.message;}finally{button.disabled=false;}});
$("#defer-lock").addEventListener("click",async()=>{try{await api("/api/control/defer","POST",{});toast("Đã hoãn khóa máy và đóng ứng dụng trong 10 phút.");await refreshChild();}catch(e){toast(e.message);}});
$("#request-kind").addEventListener("change",()=>{const app=$("#request-kind").value==="app";$("#request-app-field").hidden=!app;$("#request-app").required=app;});
$("#acknowledge").addEventListener("click",async()=>{try{await api("/api/transparency","POST",{acknowledged:!childState.transparency?.acknowledged});await refreshChild();toast("Đã ghi nhận. Phụ huynh nhận ở lần đồng bộ tiếp theo.");}catch(e){toast(e.message);}});
refreshChild();setInterval(refreshChild,1000);

$("#uninstall-form").addEventListener("submit",async event=>{
  event.preventDefault();
  if(uninstalling)return;
  const button=event.submitter||event.target.querySelector('button[type="submit"]');
  const status=$("#uninstall-status");
  const password=$("#uninstall-password").value;
  if(password.length<10||password.length>128){
    status.className="form-error";
    status.textContent="Nhập mật khẩu phụ huynh từ 10 đến 128 ký tự.";
    return;
  }
  uninstalling=true;button.disabled=true;
  status.className="muted small-text";
  status.textContent="Đang xác thực với phụ huynh…";
  try{
    await api("/api/uninstall/authorize","POST",{password});
    status.className="form-success";
    status.textContent="Đã xác thực. Phụ huynh chạy scripts/uninstall_authorized.py bằng quyền Administrator trong 10 phút để hoàn tất gỡ cài đặt.";
    await refreshChild();
  }catch(error){
    status.className="form-error";
    status.textContent=error.message;
  }finally{
    $("#uninstall-password").value="";
    uninstalling=false;button.disabled=false;
  }
});
