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
  parent_break:"Phụ huynh tạm dừng tính giờ", awaiting_pair:"Chờ ghép đôi",
  dns_config_changed:"Phát hiện cấu hình DNS Windows đã thay đổi",
  clock_anomaly:"Phát hiện đồng hồ hệ thống bị lệch giờ"};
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

const auditNames={
  account_setup:"Tạo tài khoản",login:"Đăng nhập",login_failed:"Đăng nhập thất bại",logout:"Đăng xuất",
  pair_code:"Tạo mã ghép đôi",paired:"Ghép thiết bị",daily_quota:"Đổi hạn mức ngày",
  app_rule:"Quy tắc ứng dụng",schedule_changed:"Đổi lịch dùng máy",web_policy:"Quy tắc lọc web",
  family_policy:"Hồ sơ & nhóm",age_preset:"Áp dụng mẫu độ tuổi",transparency:"Xác nhận đọc giải thích",
  exception_break:"Tạm dừng tính giờ 15 phút",exception_suspend:"Bỏ hạn mức hôm nay",
  exception_resume:"Kết thúc ngoại lệ",request_approved:"Duyệt yêu cầu của con",
  request_rejected:"Từ chối yêu cầu của con",urgent_lock:"Khóa máy ngay",
  urgent_lock_requested:"Gửi lệnh khóa máy ngay",urgent_lock_applied:"Đã khóa máy ngay",
  urgent_lock_failed:"Không khóa máy ngay được",urgent_add_time:"Cộng thêm 15 phút",
  urgent_add_time_requested:"Gửi lệnh cộng thêm 15 phút",urgent_add_time_applied:"Đã cộng thêm 15 phút",
  urgent_add_time_failed:"Không cộng thêm 15 phút được",urgent_unlock:"Cho dùng lại 15 phút",
  urgent_unlock_requested:"Gửi lệnh cho dùng lại 15 phút",urgent_unlock_applied:"Đã cho dùng lại 15 phút",
  urgent_unlock_failed:"Không áp dụng được lệnh cho dùng lại",lock_on_limit:"Bật/tắt khóa tự động khi hết giờ",
  control_policy:"Cài đặt khóa tự động",lock_queued:"Gửi lệnh nhắc và khóa máy",
  lock_warning:"Đang hiện nhắc trước khi khóa",lock_requested:"Đã gửi lệnh khóa tới Windows",
  lock_locked:"Đã khóa màn hình",lock_cancelled:"Đã hủy lệnh khóa",lock_expired:"Lệnh khóa hết hạn",
  lock_unconfirmed:"Chưa xác nhận khóa máy",lock_failed:"Không thực hiện được lệnh khóa",
  cancel_requested:"Yêu cầu hủy lệnh khóa",child_created:"Tạo hồ sơ của con",
  child_view_created:"Tạo tài khoản xem báo cáo cho con",device_removed:"Gỡ kết nối thiết bị",
  authorized_uninstall:"Gỡ cài đặt có xác nhận phụ huynh",child_data_erased:"Xóa toàn bộ dữ liệu của con",
  token_refreshed:"Gia hạn kết nối thiết bị",agent_enrolled:"Kết nối thiết bị mới",
  clock_anomaly:"Phát hiện thay đổi đồng hồ máy",
  clock_tampered:"Cảnh báo đồng hồ máy bị lệch giờ",policy_updated:"Cập nhật quy tắc"
};
const auditFieldLabels={
  weekday_seconds:"Ngày thường",weekend_seconds:"Cuối tuần",daily_seconds:"Hạn mức ngày",
  bonus_seconds:"Thời gian cộng thêm",used_seconds:"Đã dùng",daily_minutes:"Hạn mức ngày (phút)",
  lock_on_limit:"Khóa tự động khi hết giờ",enabled:"Trạng thái",blocked:"Chặn ứng dụng",
  age_band:"Nhóm tuổi",child_name:"Tên gọi của con",name:"Tên",label:"Tên ứng dụng",
  category:"Nhóm",group_limits:"Hạn mức theo nhóm",status:"Trạng thái",feedback:"Lời nhắn",
  safe_search:"Tìm kiếm an toàn",youtube_restricted:"Chế độ hạn chế YouTube",
  default_action:"Mặc định web",allow_domains:"Trang luôn cho phép",block_domains:"Trang bị chặn",
  acknowledged:"Con đã đọc giải thích",version:"Phiên bản",action:"Thao tác",
  detail:"Chi tiết",drift_seconds:"Độ lệch đồng hồ",break_until:"Tạm dừng đến",
  suspend_day:"Bỏ hạn mức ngày",schedule:"Lịch",matrix:"Lịch tuần 7×48",windows:"Khung giờ",
  categories:"Danh mục lọc web",device_id:"Thiết bị",request_id:"Yêu cầu",command_id:"Lệnh",
  source:"Nguồn phát hiện",detected_at:"Thời điểm phát hiện"
};
const webCategoryLabels={education:"Giáo dục",entertainment:"Giải trí",social:"Mạng xã hội",games:"Trò chơi",age_inappropriate:"Chưa phù hợp tuổi",uncategorized:"Chưa phân loại"};
const webActionLabels={allow:"Cho phép",block:"Chặn",schedule:"Theo lịch"};
function parseAuditPayload(value) {
  if (typeof value === "string") {
    const trimmed = value.trim();
    if ((trimmed.startsWith("{") && trimmed.endsWith("}")) || (trimmed.startsWith("[") && trimmed.endsWith("]"))) {
      try { return parseAuditPayload(JSON.parse(trimmed)); } catch (_) { return value; }
    }
    return value;
  }
  if (Array.isArray(value)) return value.map(parseAuditPayload);
  if (value && typeof value === "object") {
    const out = {};
    for (const [k, v] of Object.entries(value)) out[k] = parseAuditPayload(v);
    return out;
  }
  return value;
}
function summarizeWebPolicy(raw) {
  const p = parseAuditPayload(raw);
  if (!p || typeof p !== "object") return "Chưa có quy tắc lọc web";
  if (!p.enabled) return "Đang tắt lọc web";
  const parts = ["Đang bật lọc web"];
  if (p.default_action === "block") parts.push("mặc định chặn trang ngoài danh sách");
  const blocked = Array.isArray(p.block_domains) ? p.block_domains : [];
  const allowed = Array.isArray(p.allow_domains) ? p.allow_domains : [];
  if (blocked.length) parts.push(`chặn ${blocked.length} trang (${blocked.slice(0, 5).join(", ")}${blocked.length > 5 ? ", ..." : ""})`);
  if (allowed.length) parts.push(`luôn cho phép ${allowed.length} trang (${allowed.slice(0, 5).join(", ")}${allowed.length > 5 ? ", ..." : ""})`);
  const cats = Array.isArray(p.categories) ? p.categories : [];
  const blockedCats = cats.filter(c => c.action === "block").map(c => webCategoryLabels[c.category] || c.category);
  const schedCats = cats.filter(c => c.action === "schedule").map(c => webCategoryLabels[c.category] || c.category);
  if (blockedCats.length) parts.push(`chặn nhóm: ${blockedCats.join(", ")}`);
  if (schedCats.length) parts.push(`giới hạn giờ nhóm: ${schedCats.join(", ")}`);
  parts.push(`Tìm kiếm an toàn: ${p.safe_search ? "Bật" : "Tắt"}`);
  parts.push(`Hạn chế YouTube: ${p.youtube_restricted ? "Bật" : "Tắt"}`);
  return parts.join(" · ");
}
function summarizeSchedule(raw) {
  const s = parseAuditPayload(raw);
  if (!s || typeof s !== "object" || !s.enabled) return "Chưa giới hạn khung giờ";
  return `Lịch dùng máy đang bật (${scheduleText(s)})`;
}
function formatAuditValue(value) {
  value = parseAuditPayload(value);
  if (value === null || value === undefined || value === "") return "Không có";
  if (typeof value === "boolean") return value ? "Bật" : "Tắt";
  if (typeof value === "number" || typeof value === "string") return String(value);
  if (Array.isArray(value)) return value.length ? `${value.length} mục` : "Không có";
  const entries = Object.entries(value).filter(([, v]) => v !== undefined && v !== null && v !== "");
  if (!entries.length) return "Không có";
  return entries.map(([k, v]) => {
    const label = auditFieldLabels[k] || k;
    if (k === "web_policy") return `${label}: ${summarizeWebPolicy(v)}`;
    if (k === "schedule_policy" || k === "schedule" || k === "limited_schedule") return `${label}: ${summarizeSchedule(v)}`;
    if (k.endsWith("_seconds") && typeof v === "number") return `${label}: ${v < 0 ? "-" : ""}${duration(Math.abs(v))}`;
    if (k === "detected_at" && typeof v === "string") {
      const ts = Date.parse(v);
      return `${label}: ${Number.isFinite(ts) ? new Date(ts).toLocaleString("vi-VN", {timeZone: "Asia/Ho_Chi_Minh"}) : v}`;
    }
    if (k === "break_until" && typeof v === "number") return `${label}: ${localTime(v)}`;
    if (k === "group_limits" && v && typeof v === "object") {
      const items = Object.entries(v).map(([g, m]) => `${categoryText[g] || g} ${m} phút`);
      return `${label}: ${items.length ? items.join(", ") : "Không giới hạn"}`;
    }
    if (k === "status" && typeof v === "string") return `${label}: ${statusText[v] || controlText[v] || v}`;
    if (k === "default_action") return `${label}: ${v === "block" ? "Chặn" : "Cho phép"}`;
    if (k === "category" && typeof v === "string") return `${label}: ${categoryText[v] || v}`;
    if (k === "matrix" && Array.isArray(v)) {
      const n = v.reduce((sum, row) => sum + [...String(row)].filter(bit => bit === "1").length, 0);
      return `${label}: ${n} ô được phép`;
    }
    if (typeof v === "boolean") return `${label}: ${v ? "Bật" : "Tắt"}`;
    if (Array.isArray(v)) return `${label}: ${v.length ? (v.every(x => typeof x === "string") ? v.slice(0, 5).join(", ") + (v.length > 5 ? ` (+${v.length - 5})` : "") : `${v.length} mục`) : "Không có"}`;
    if (typeof v === "object") return `${label}: ${formatAuditValue(v)}`;
    return `${label}: ${v}`;
  }).join(" · ");
}
function describeAuditSentence(a) {
  const oldV = parseAuditPayload(a.old_value);
  const newV = parseAuditPayload(a.new_value);
  if (a.action === "web_policy") {
    const oldP = (oldV && typeof oldV === "object" && "web_policy" in oldV) ? parseAuditPayload(oldV.web_policy) : oldV;
    const newP = (newV && typeof newV === "object" && "web_policy" in newV) ? parseAuditPayload(newV.web_policy) : newV;
    if (newP && typeof newP === "object") {
      const changes = [];
      const wasEnabled = Boolean(oldP && typeof oldP === "object" && oldP.enabled);
      if (!wasEnabled && newP.enabled) changes.push("bật lọc web");
      else if (wasEnabled && !newP.enabled) changes.push("tắt lọc web");
      const oldBlock = Array.isArray(oldP?.block_domains) ? oldP.block_domains : [];
      const newBlock = Array.isArray(newP.block_domains) ? newP.block_domains : [];
      const addedBlock = newBlock.filter(x => !oldBlock.includes(x));
      const removedBlock = oldBlock.filter(x => !newBlock.includes(x));
      if (addedBlock.length) changes.push(`chặn thêm trang ${addedBlock.slice(0, 5).join(", ")}${addedBlock.length > 5 ? " ..." : ""}`);
      if (removedBlock.length) changes.push(`bỏ chặn trang ${removedBlock.slice(0, 5).join(", ")}${removedBlock.length > 5 ? " ..." : ""}`);
      const oldAllow = Array.isArray(oldP?.allow_domains) ? oldP.allow_domains : [];
      const newAllow = Array.isArray(newP.allow_domains) ? newP.allow_domains : [];
      const addedAllow = newAllow.filter(x => !oldAllow.includes(x));
      const removedAllow = oldAllow.filter(x => !newAllow.includes(x));
      if (addedAllow.length) changes.push(`cho phép thêm trang ${addedAllow.slice(0, 5).join(", ")}${addedAllow.length > 5 ? " ..." : ""}`);
      if (removedAllow.length) changes.push(`bỏ trang khỏi mục luôn cho phép: ${removedAllow.slice(0, 5).join(", ")}${removedAllow.length > 5 ? " ..." : ""}`);
      if (oldP && typeof oldP === "object") {
        if (Boolean(oldP.safe_search) !== Boolean(newP.safe_search)) changes.push(`${newP.safe_search ? "bật" : "tắt"} Tìm kiếm an toàn`);
        if (Boolean(oldP.youtube_restricted) !== Boolean(newP.youtube_restricted)) changes.push(`${newP.youtube_restricted ? "bật" : "tắt"} Chế độ hạn chế YouTube`);
        if (oldP.default_action && newP.default_action && oldP.default_action !== newP.default_action) {
          changes.push(`đổi mặc định web sang ${newP.default_action === "block" ? "Chặn" : "Cho phép"}`);
        }
        const oldCats = Object.fromEntries((oldP.categories || []).map(c => [c.category, c.action]));
        for (const c of (newP.categories || [])) {
          if (oldCats[c.category] && oldCats[c.category] !== c.action) {
            changes.push(`đổi nhóm ${webCategoryLabels[c.category] || c.category} sang ${webActionLabels[c.action] || c.action}`);
          }
        }
      }
      if (changes.length) return `Bố mẹ đã ${changes.join("; ")}.`;
    }
    return "Bố mẹ đã cập nhật quy tắc lọc web.";
  }
  if (a.action === "daily_quota" && newV && typeof newV === "object") {
    if (newV.weekday_seconds != null && newV.weekend_seconds != null) {
      return `Bố mẹ đổi giới hạn dùng máy: ngày thường ${duration(newV.weekday_seconds)}, cuối tuần ${duration(newV.weekend_seconds)}.`;
    }
    if (newV.daily_seconds != null) return `Bố mẹ đổi giới hạn dùng máy mỗi ngày thành ${duration(newV.daily_seconds)}.`;
  }
  if (a.action === "schedule_changed") {
    const s = (newV && typeof newV === "object" && "schedule_policy" in newV) ? parseAuditPayload(newV.schedule_policy) : newV;
    return s && s.enabled ? `Bố mẹ đã bật lịch dùng máy (${scheduleText(s)}).` : "Bố mẹ đã tắt giới hạn khung giờ dùng máy.";
  }
  if (a.action === "lock_on_limit" || a.action === "control_policy") {
    return newV?.lock_on_limit ? "Bố mẹ đã bật tự động khóa màn hình khi hết giờ." : "Bố mẹ đã tắt tự động khóa màn hình khi hết giờ.";
  }
  if (a.action === "app_rule" && newV && typeof newV === "object") {
    const appName = newV.label || newV.process_name || "ứng dụng";
    if (newV.enabled === false) return `Bố mẹ đã tắt hạn chế cho ứng dụng ${appName}.`;
    if (newV.blocked) return `Bố mẹ đã đặt chặn ứng dụng ${appName}.`;
    if (newV.daily_minutes) return `Bố mẹ giới hạn ứng dụng ${appName} tối đa ${newV.daily_minutes} phút mỗi ngày.`;
    return `Bố mẹ đã cập nhật quy tắc cho ứng dụng ${appName}.`;
  }
  if (a.action === "family_policy" || a.action === "age_preset") return "Bố mẹ đã cập nhật hồ sơ và hạn mức theo nhóm ứng dụng.";
  if (a.action === "request_approved") return newV?.feedback ? `Bố mẹ đã đồng ý yêu cầu của em: “${newV.feedback}”.` : "Bố mẹ đã đồng ý yêu cầu của em.";
  if (a.action === "request_rejected") return newV?.feedback ? `Bố mẹ chưa đồng ý yêu cầu của em: “${newV.feedback}”.` : "Bố mẹ chưa đồng ý yêu cầu của em.";
  if (String(a.action).startsWith("urgent_add_time")) return "Bố mẹ đã cộng thêm 15 phút dùng máy cho em.";
  if (String(a.action).startsWith("urgent_unlock")) return "Bố mẹ đã cho em dùng lại máy thêm 15 phút.";
  if (String(a.action).startsWith("urgent_lock")) return "Bố mẹ đã gửi lệnh khóa màn hình.";
  if (a.action === "exception_break") return "Bố mẹ đã tạm dừng tính giờ trong 15 phút.";
  if (a.action === "exception_suspend") return "Bố mẹ đã tạm bỏ hạn mức thời lượng trong hôm nay.";
  if (a.action === "exception_resume") return "Bố mẹ đã bật lại việc tính giờ và hạn mức bình thường.";
  if (a.action === "clock_anomaly") {
    return "Hệ thống phát hiện đồng hồ trên máy bị thay đổi so với mốc thời gian tin cậy.";
  }
  if (a.action === "clock_tampered") {
    const drift = Math.abs(Number(newV?.drift_seconds || 0));
    return drift ? `Hệ thống phát hiện đồng hồ máy bị lệch khoảng ${duration(drift)} so với giờ chuẩn.` : "Hệ thống phát hiện đồng hồ máy bị lệch giờ.";
  }
  if (a.action === "transparency") return "Em đã xác nhận đọc bản giải thích về ứng dụng.";
  if (a.action === "paired" || a.action === "agent_enrolled") return "Máy tính của em đã được kết nối với tài khoản phụ huynh.";
  if (a.action === "child_data_erased") return "Bố mẹ đã xóa dữ liệu lịch sử sử dụng của em.";
  const base = auditNames[a.action];
  return base ? `${base}.` : "Cập nhật hoạt động.";
}
function childAudit(items = [], openKeys = new Set()) {
  const roles = {parent:"Phụ huynh", device:"Máy của em", system:"Hệ thống", admin:"Quản trị viên"};
  const visible = items.filter(a => a.action !== "token_refreshed");
  if (!visible.length) return "Chưa có thay đổi luật.";
  const renderItem = (a, index) => {
    const who = a.actor_name || roles[a.role] || "Hệ thống";
    const at = new Date(a.at*1000).toLocaleString("vi-VN", {timeZone:"Asia/Ho_Chi_Minh"});
    const key = String(a.id ?? `${a.action}-${a.at}-${index}`);
    const open = openKeys.has(key) ? " open" : "";
    return `<article class="request"><strong>${escapeHtml(auditNames[a.action]||"Cập nhật hoạt động")}</strong><p class="audit-summary">${escapeHtml(describeAuditSentence(a))}</p><p class="muted small-text">${escapeHtml(who)} · ${escapeHtml(at)}</p><details data-audit-key="${escapeHtml(key)}"${open}><summary>Xem chi tiết trước và sau</summary><p class="audit-diff">Trước: ${escapeHtml(formatAuditValue(a.old_value))}</p><p class="audit-diff">Sau: ${escapeHtml(formatAuditValue(a.new_value))}</p></details></article>`;
  };
  const recent = visible.slice(0, 5).map(renderItem).join("");
  const older = visible.slice(5);
  if (!older.length) return recent;
  const moreOpen = openKeys.has("__more__") ? " open" : "";
  return `${recent}<details class="past-apps" data-audit-key="__more__"${moreOpen}><summary>Xem thêm ${older.length} mục cũ hơn</summary>${older.map((a, i) => renderItem(a, i + 5)).join("")}</details>`;
}

function childSummaryCards(report = {}) {
  const topApps = (report.top_apps || []).slice(0, 3).map(a => `${escapeHtml(a.subject)} (${duration(a.seconds)})`).join(", ") || "Chưa có ứng dụng nào";
  const topDomains = (report.top_domains || []).slice(0, 3).map(a => `${escapeHtml(a.subject)} (${a.queries} lượt)`).join(", ") || "Chưa có trang web nào";
  const clockSvg = `<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="#dbeafe"/><circle cx="24" cy="24" r="15" fill="#ffffff" stroke="#2563eb" stroke-width="2.5"/><path d="M24 15v9l6 4" fill="none" stroke="#1d4ed8" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const appSvg = `<svg viewBox="0 0 48 48" aria-hidden="true"><rect x="4" y="4" width="40" height="40" rx="12" fill="#e0f2fe"/><rect x="11" y="13" width="26" height="17" rx="3" fill="#ffffff" stroke="#0284c7" stroke-width="2.5"/><path d="M8 34h32" stroke="#0369a1" stroke-width="3" stroke-linecap="round"/><circle cx="18" cy="21" r="2.2" fill="#38bdf8"/><rect x="23" y="19" width="9" height="4" rx="2" fill="#0284c7"/></svg>`;
  const shieldSvg = `<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="#dcfce7"/><path d="M24 10l11 4v9c0 7.5-4.7 13.4-11 15.5C17.7 36.4 13 30.5 13 23v-9l11-4z" fill="#ffffff" stroke="#15803d" stroke-width="2.5" stroke-linejoin="round"/><path d="M19 24l3.5 3.5L30 20" fill="none" stroke="#16a34a" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  return `<div class="child-summary-grid"><article class="child-summary-card">${clockSvg}<div><h4>Hôm nay em đã dùng</h4><p><strong>${duration(report.today_seconds || 0)}</strong> · Bố mẹ xem cùng số liệu này với em.</p></div></article><article class="child-summary-card">${appSvg}<div><h4>Ứng dụng em dùng nhiều</h4><p>${topApps}</p></div></article><article class="child-summary-card">${shieldSvg}<div><h4>Trang web & bảo vệ</h4><p>${topDomains} · Đã nhắc/chặn <strong>${report.blocked_count || 0}</strong> lần.</p></div></article></div>`;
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
