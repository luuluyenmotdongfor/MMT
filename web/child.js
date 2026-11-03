"use strict";
let childState, loading=false;
async function refreshChild(){
  if(loading)return;loading=true;
  try{
    childState=await api("/api/state");csrf=childState.csrf;
    const s=childState;
    $("#pair-section").hidden=s.paired;$("#child-app").hidden=!s.paired;
    $("#child-connection").className=`badge ${s.online?"online":""}`;
    $("#child-connection").textContent=s.paired?(s.online?"● Đã kết nối phụ huynh":"○ Chưa kết nối server"):"Agent sẵn sàng ghép đôi";
    if(s.paired){
      $("#child-name").textContent=`${s.name} · ${s.day.split("-").reverse().join("/")}`;
      $("#remaining").textContent=clock(s.remaining_seconds);
      $("#time-ring").style.setProperty("--progress",`${100*Math.min(1,s.used_seconds/s.limit_seconds)}%`);
      $("#usage-text").textContent=`Con đã dùng ${duration(s.used_seconds)} trong ${duration(s.limit_seconds)} được phép${s.bonus_seconds?`, gồm ${duration(s.bonus_seconds)} được cộng thêm`:""}.`;
      $("#timer-status").textContent=s.active?"Đang tính giờ demo":s.remaining_seconds?"Đang tạm dừng":"Đã hết giờ demo";
      $("#timer-status").className=`badge ${s.active?"online":""}`;
      $("#timer-toggle").textContent=s.active?"Tạm dừng demo":"Bắt đầu demo";
      $("#timer-toggle").disabled=!s.remaining_seconds;
      $("#time-warning").hidden=s.remaining_seconds>600;
      $("#time-warning").textContent=s.remaining_seconds?"Sắp hết thời gian demo. Con có thể xin thêm giờ ở bên dưới.":"Đồng hồ demo đã dừng. Con có thể xin thêm giờ; máy Windows vẫn dùng bình thường.";
      $("#sync-error").textContent=s.error;
      $("#child-history").innerHTML=s.requests.length?s.requests.map(r=>`<article class="request"><div class="row"><strong>Thêm ${r.minutes} phút</strong>${statusBadge(r.status)}</div><p class="small-text">${escapeHtml(r.reason)}</p><span class="muted small-text">${escapeHtml(r.day)}</span></article>`).join(""):'<p class="muted">Lời nhắn và phản hồi của phụ huynh sẽ xuất hiện ở đây.</p>';
    }
  }catch(e){$("#child-connection").className="badge error";$("#child-connection").textContent="Mất kết nối agent";$("#sync-error").textContent=e.message;$("#child-pair-error").textContent=e.message;}
  finally{loading=false;}
}
$("#child-pair-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;$("#child-pair-error").textContent="";try{await api("/api/pair","POST",{code:$("#code").value.trim().toUpperCase()});await refreshChild();toast("Đã kết nối với phụ huynh!");}catch(e){$("#child-pair-error").textContent=e.message;}finally{button.disabled=false;}});
$("#timer-toggle").addEventListener("click",async()=>{try{await api("/api/timer","POST",{active:!childState.active});await refreshChild();}catch(e){toast(e.message);}});
$("#extra-time-form").addEventListener("submit",async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;$("#request-error").textContent="";try{await api("/api/requests","POST",{minutes:Number($("#minutes").value),reason:$("#reason").value});$("#reason").value="";toast("Đã lưu lời nhắn. Agent sẽ gửi ở lần đồng bộ tiếp theo.");await refreshChild();}catch(e){$("#request-error").textContent=e.message;}finally{button.disabled=false;}});
refreshChild();setInterval(refreshChild,1000);
