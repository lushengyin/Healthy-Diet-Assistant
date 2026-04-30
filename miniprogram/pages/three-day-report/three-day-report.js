const app = getApp();
const api = require('../../utils/api');

Page({
  data: {
    diagnosis: null,
    loading: false,
    isFree: true,
    insufficientData: false,
    errorMessage: ''
  },

  onLoad() {
    this.loadSubscription();
    this.loadDiagnosis();
  },

  async loadSubscription() {
    try {
      const sub = await api.getSubscriptionStatus();
      this.setData({ isFree: sub.plan === 'free' });
    } catch (err) {
      // Default to free tier
    }
  },

  async loadDiagnosis() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    this.setData({ loading: true, errorMessage: '' });

    try {
      const result = await api.getThreeDayDiagnosis();
      if (result.has_data) {
        this.setData({
          diagnosis: result,
          insufficientData: false
        });
      } else {
        this.setData({
          diagnosis: null,
          insufficientData: true
        });
      }
    } catch (err) {
      this.setData({ errorMessage: err.message || '加载失败，请稍后重试' });
    } finally {
      this.setData({ loading: false });
    }
  },

  getDirectionIcon(direction) {
    if (direction === 'up') return '↑';
    if (direction === 'down') return '↓';
    return '→';
  },

  getDirectionClass(direction) {
    if (direction === 'up') return 'dir-up';
    if (direction === 'down') return 'dir-down';
    return 'dir-stable';
  },

  goSubscription() {
    wx.navigateTo({ url: '/pages/subscription/subscription' });
  }
});
