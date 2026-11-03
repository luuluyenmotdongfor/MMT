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
