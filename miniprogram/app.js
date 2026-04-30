const auth = require('./utils/auth');
const config = require('./utils/config');

App({
  onLaunch() {
    this.checkAndRoute();
  },

  async checkAndRoute() {
    const status = await auth.checkLoginStatus();

    if (status.loggedIn && status.hasProfile) {
      // Returning user with profile → homepage
      this.globalData.isLoggedIn = true;
      this.globalData.hasProfile = true;
      this.globalData.profile = status.profile;
      wx.switchTab({ url: '/pages/index/index' });
    } else if (status.loggedIn && !status.hasProfile) {
      // Logged in but no profile → onboarding
      this.globalData.isLoggedIn = true;
      this.globalData.hasProfile = false;
      wx.redirectTo({ url: '/pages/onboarding/onboarding' });
    } else {
      // Not logged in → onboarding (which triggers login first)
      this.globalData.isLoggedIn = false;
      this.globalData.hasProfile = false;
    }
  },

  /**
   * Ensure user is authenticated. If not, trigger login flow.
   * Returns true if authenticated, false otherwise.
   */
  async ensureAuth() {
    if (this.globalData.isLoggedIn && this.globalData.hasProfile) {
      return true;
    }

    if (!this.globalData.isLoggedIn) {
      try {
        const result = await auth.login();
        this.globalData.isLoggedIn = true;
        this.globalData.user = result.user;

        if (result.hasProfile) {
          const profile = await require('./utils/api').getUserProfile();
          this.globalData.hasProfile = true;
          this.globalData.profile = profile;
          return true;
        } else {
          wx.redirectTo({ url: '/pages/onboarding/onboarding' });
          return false;
        }
      } catch (err) {
        wx.showToast({ title: '登录失败，请重试', icon: 'none' });
        return false;
      }
    }

    return false;
  },

  globalData: {
    isLoggedIn: false,
    hasProfile: false,
    user: null,
    profile: null
  }
});
