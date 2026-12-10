"use strict";
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const duration = (seconds) => {
  seconds = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(seconds / 3600), minutes = Math.floor(seconds / 60) % 60;
  return hours ? `${hours}g ${minutes}p` : seconds < 60 ? `${seconds} giây` : `${minutes} phút`;
};
const clock = (seconds) => [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60].map(v => String(Math.floor(v)).padStart(2, "0")).join(":");
const statusText = {queued:"Chờ gửi", pending:"Chờ duyệt", approved:"Đã duyệt", rejected:"Từ chối", expired:"Hết ngày"};
const activityText = {unknown:"Chưa có trạng thái", demo_running:"Đang chạy demo", demo_paused:"Demo tạm dừng",
  active:"Đang sử dụng máy", idle:"Tạm dừng · không thao tác", locked:"Tạm dừng · màn hình khóa",
  disconnected:"Tạm dừng · phiên không hoạt động", sensor_error:"Tạm dừng · lỗi đọc Windows",
  unsupported:"Cần Windows 10/11", resuming:"Lấy lại mẫu sau gián đoạn", starting:"Đang lấy mẫu",
  parent_break:"Phụ huynh tạm dừng tính giờ", awaiting_pair:"Chờ ghép đôi"};
const localTime = value => new Date(value*1000).toLocaleTimeString("vi-VN", {timeZone:"Asia/Ho_Chi_Minh",hour12:false});
const statusBadge = status => `<span class="badge ${escapeHtml(status)}">${statusText[status] || escapeHtml(status)}</span>`;
let csrf = "", toastTimeout;
function toast(message) {
  $("#toast").textContent = message;
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => { $("#toast").textContent = ""; }, 4500);
}
async function api(path, method = "GET", body = undefined) {
  let response;
  try {
    response = await fetch(path, {method, credentials:"same-origin", signal:AbortSignal.timeout(12000),
      headers:{"Content-Type":"application/json", "X-CSRF-Token":csrf},
      body:body === undefined ? undefined : JSON.stringify(body)});
  } catch (_) { throw new Error("Không kết nối được. Kiểm tra cửa sổ chạy demo còn mở nhé."); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Thông tin chưa hợp lệ. Kiểm tra lại các ô nhập nhé.");
    error.status = response.status;
    throw error;
  }
  return data;
}

const auditNames={account_setup:"Tạo tài khoản",login:"Đăng nhập",login_failed:"Đăng nhập thất bại",logout:"Đăng xuất",pair_code:"Tạo mã ghép đôi",paired:"Ghép thiết bị",daily_quota:"Đổi hạn mức ngày",app_rule:"Quy tắc ứng dụng",schedule_changed:"Đổi lịch",web_policy:"Quy tắc lọc web",family_policy:"Hồ sơ & nhóm",age_preset:"Mẫu độ tuổi",transparency:"Xác nhận đọc giải thích",exception_break:"Tạm dừng tính giờ",exception_suspend:"Bỏ hạn mức hôm nay",exception_resume:"Kết thúc ngoại lệ",request_approved:"Duyệt yêu cầu",request_rejected:"Từ chối yêu cầu",urgent_lock:"Khóa máy",urgent_add_time:"Cộng 15 phút",urgent_unlock:"Cho dùng lại",child_data_erased:"Xóa dữ liệu",token_refreshed:"Gia hạn kết nối",agent_enrolled:"Kết nối máy"};
function childAudit(items = []) {
  const roles = {parent:"Phụ huynh", device:"Máy của em", system:"Hệ thống", admin:"Quản trị viên"};
  return items.map(a => {
    const who = a.actor_name || roles[a.role] || "Hệ thống";
    const at = new Date(a.at*1000).toLocaleString("vi-VN", {timeZone:"Asia/Ho_Chi_Minh"});
    return `<article class="request"><strong>${escapeHtml(auditNames[a.action]||"Cập nhật hoạt động")}</strong><p>${escapeHtml(who)} · ${escapeHtml(at)}</p><details><summary>Xem thay đổi</summary><p>Trước: ${escapeHtml(JSON.stringify(a.old_value??null))}</p><p>Sau: ${escapeHtml(JSON.stringify(a.new_value??null))}</p></details></article>`;
  }).join("") || "Chưa có thay đổi luật.";
}

function childWeekChart(week = [], caption = "Em dùng máy bao lâu mỗi ngày?") {
  if (!week.length) return "";
  const max = Math.max(1, ...week.map(row => row.seconds));
  return `<figure class="child-week-chart"><figcaption>${escapeHtml(caption)}</figcaption>${week.map(row =>
    `<div><span>${escapeHtml(row.day)}</span><meter min="0" max="${max}" value="${Number(row.seconds)}" aria-label="Thời gian dùng máy"></meter><strong>${duration(row.seconds)}</strong></div>`
  ).join("")}</figure>`;
}

const controlText = {applied:"Đã áp dụng chính sách",closed:"Đã xác nhận đóng app",queued:"Chờ agent", warning:"Đang nhắc 30 giây", cancel_requested:"Đang gửi yêu cầu hủy", cancelled:"Đã hủy", expired:"Lệnh hết hạn", requested:"Đã gửi Windows · chờ xác nhận", locked:"Đã xác nhận khóa", unconfirmed:"Chưa xác nhận khóa", failed:"Không thực hiện được"};
const controlBadge = status => `<span class="badge ${status==="locked"?"online":""}">${escapeHtml(controlText[status]||status)}</span>`;

const categoryText = {study:"Học tập",browser:"Trình duyệt",entertainment:"Giải trí",game:"Game",other:"Khác"};
const dayText = ["T2","T3","T4","T5","T6","T7","CN"];
const minuteText = n => `${String(Math.floor(n/60)).padStart(2,"0")}:${String(n%60).padStart(2,"0")}`;
function scheduleText(schedule){
 if(!schedule?.enabled)return "Chưa giới hạn khung giờ";
 if(schedule.matrix){const n=schedule.matrix.reduce((sum,row)=>sum+[...row].filter(bit=>bit==="1").length,0);return `${n} ô được phép · 30 phút/ô (7×48)`;}
 return (schedule.windows||[]).map(w=>`${w.days.map(d=>dayText[d]).join(", ")} · ${w.start===0&&w.end===1440?"Cả ngày":`${minuteText(w.start)}–${minuteText(w.end)}${w.start>w.end?" (qua đêm)":""}`}`).join("; ");
}
