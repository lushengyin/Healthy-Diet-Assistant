const api = require('./api');
const config = require('./config');

/**
 * Authentication helper for WeChat mini-program.
 * Handles login flow, token storage, and session validation.
 */

/**
 * Execute full login flow:
 * 1. Call wx.login() to get WeChat code
 * 2. Exchange code for JWT token via backend
 * 3. Store token and user info
 * Returns user info object or throws error.
 */
async function login() {
  // Dev mode: skip wx.login, use dev-login endpoint directly
  if (config.DEV_MODE) {
    const username = 'dev_user_' + Date.now();
    try {
      const result = await api.devLogin(username);
      wx.setStorageSync(config.STORAGE_KEYS.TOKEN, result.access_token);
      // New dev user won't have profile
      wx.setStorageSync(config.STORAGE_KEYS.IS_NEW_USER, true);
      return { token: result.access_token, hasProfile: false };
    } catch (err) {
      throw err;
    }
  }

  return new Promise((resolve, reject) => {
    wx.login({
      success: async (loginRes) => {
        if (!loginRes.code) {
          reject(new Error('微信登录失败'));
          return;
        }

        try {
          const result = await api.wechatLogin(loginRes.code);
          wx.setStorageSync(config.STORAGE_KEYS.TOKEN, result.access_token);

          // Check if user has profile
          const hasProfile = result.has_profile || false;
          wx.setStorageSync(config.STORAGE_KEYS.IS_NEW_USER, !hasProfile);

          resolve({
            user: result.user,
            token: result.access_token,
            hasProfile
          });
        } catch (err) {
          reject(err);
        }
      },
      fail: () => reject(new Error('微信登录失败'))
    });
  });
}

/**
 * Check if user is logged in with valid token.
 * Returns { loggedIn, hasProfile } status.
 */
async function checkLoginStatus() {
  const token = wx.getStorageSync(config.STORAGE_KEYS.TOKEN);
  if (!token) {
    return { loggedIn: false, hasProfile: false };
  }

  try {
    const profile = await api.getUserProfile();
    wx.setStorageSync(config.STORAGE_KEYS.USER_PROFILE, profile);
    wx.setStorageSync(config.STORAGE_KEYS.IS_NEW_USER, false);
    return { loggedIn: true, hasProfile: true, profile };
  } catch (err) {
    // Token invalid or expired
    wx.removeStorageSync(config.STORAGE_KEYS.TOKEN);
    wx.removeStorageSync(config.STORAGE_KEYS.USER_PROFILE);
    return { loggedIn: false, hasProfile: false };
  }
}

/**
 * Get stored token.
 */
function getToken() {
  return wx.getStorageSync(config.STORAGE_KEYS.TOKEN);
}

/**
 * Clear all auth data (logout).
 */
function logout() {
  wx.removeStorageSync(config.STORAGE_KEYS.TOKEN);
  wx.removeStorageSync(config.STORAGE_KEYS.USER_INFO);
  wx.removeStorageSync(config.STORAGE_KEYS.USER_PROFILE);
  wx.removeStorageSync(config.STORAGE_KEYS.IS_NEW_USER);
}

module.exports = {
  login,
  checkLoginStatus,
  getToken,
  logout
};
