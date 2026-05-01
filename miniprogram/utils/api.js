const config = require('./config');

/**
 * Unified HTTP request wrapper.
 * Auto-attaches JWT token and handles common error cases.
 */
function request(path, options = {}) {
  const { method = 'GET', data, needAuth = true, showLoading = false } = options;
  const token = needAuth ? wx.getStorageSync(config.STORAGE_KEYS.TOKEN) : null;

  if (showLoading) {
    wx.showLoading({ title: '加载中...', mask: true });
  }

  return new Promise((resolve, reject) => {
    wx.request({
      url: config.API_BASE_URL + path,
      method,
      data,
      header: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {})
      },
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
        } else if (res.statusCode === 401) {
          // Token expired — clear and redirect to login
          wx.removeStorageSync(config.STORAGE_KEYS.TOKEN);
          wx.removeStorageSync(config.STORAGE_KEYS.USER_PROFILE);
          wx.reLaunch({ url: '/pages/onboarding/onboarding' });
          reject(new Error('登录已过期，请重新登录'));
        } else if (res.statusCode === 429) {
          reject(new Error('今日使用次数已用完，开通Pro解锁更多'));
        } else {
          const msg = (res.data && res.data.detail) || '请求失败，请稍后重试';
          reject(new Error(msg));
        }
      },
      fail(err) {
        reject(new Error('网络异常，请检查网络连接'));
      },
      complete() {
        if (showLoading) {
          wx.hideLoading();
        }
      }
    });
  });
}

// Auth APIs
function devLogin(username) {
  return request('/auth/dev-login', {
    method: 'POST',
    data: { username },
    needAuth: false
  });
}

function wechatLogin(code) {
  return request('/auth/wechat-login', {
    method: 'POST',
    data: { code },
    needAuth: false
  });
}

function getUserProfile() {
  return request('/me');
}

function updateUserProfile(profileData) {
  return request('/me/profile', {
    method: 'PUT',
    data: profileData
  });
}

function getNotificationSettings() {
  return request('/me/notification-settings');
}

function updateNotificationSettings(settings) {
  return request('/me/notification-settings', {
    method: 'PUT',
    data: settings
  });
}

// Food record APIs
function getTodayRecords() {
  return request('/food-records/today');
}

function createFoodRecord(rawText, mealType) {
  return request('/food-records', {
    method: 'POST',
    data: { raw_text: rawText, meal_type: mealType }
  });
}

function getFoodRecords(params) {
  const query = Object.keys(params)
    .map(k => `${k}=${encodeURIComponent(params[k])}`)
    .join('&');
  return request(`/food-records?${query}`);
}

function getFoodRecordDetail(id) {
  return request(`/food-records/${id}`);
}

function updateFoodRecord(id, data) {
  return request(`/food-records/${id}`, {
    method: 'PUT',
    data
  });
}

function deleteFoodRecord(id) {
  return request(`/food-records/${id}`, {
    method: 'DELETE'
  });
}

// Daily report APIs
function getDailyReport(date) {
  return request(`/reports/daily?date=${date}`);
}

function generateDailyReport() {
  return request('/reports/daily/generate', {
    method: 'POST'
  });
}

// Subscription APIs
function getSubscriptionStatus() {
  return request('/subscription/status');
}

// Payment APIs
function createPaymentOrder(plan) {
  return request('/payment/create-order', {
    method: 'POST',
    data: { plan }
  });
}

// AI Chat API
function aiChat(question) {
  return request('/ai/chat', {
    method: 'POST',
    data: { question }
  });
}

// Three-day diagnosis API
function getThreeDayDiagnosis() {
  return request('/reports/diagnosis/three-days');
}

// Weekly report APIs
function getWeeklyReport(weekStart) {
  return request(`/reports/weekly?week_start=${weekStart}`);
}

function getCurrentWeeklyReport() {
  return request('/reports/weekly/current');
}

function generateWeeklyReport() {
  return request('/reports/weekly/generate', {
    method: 'POST'
  });
}

module.exports = {
  request,
  devLogin,
  wechatLogin,
  getUserProfile,
  updateUserProfile,
  getNotificationSettings,
  updateNotificationSettings,
  getTodayRecords,
  createFoodRecord,
  getFoodRecords,
  getFoodRecordDetail,
  updateFoodRecord,
  deleteFoodRecord,
  getDailyReport,
  generateDailyReport,
  getSubscriptionStatus,
  createPaymentOrder,
  aiChat,
  getThreeDayDiagnosis,
  getWeeklyReport,
  getCurrentWeeklyReport,
  generateWeeklyReport
};
