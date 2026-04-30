const app = getApp();
const api = require('../../utils/api');

Page({
  data: {
    report: null,
    loading: false,
    generating: false,
    isFree: true,
    hasData: false,
    upgradePrompt: null,
    errorMessage: ''
  },

  onLoad() {
    this.loadSubscription();
    this.loadReport();
  },

  async loadSubscription() {
    try {
      const sub = await api.getSubscriptionStatus();
      this.setData({ isFree: sub.plan === 'free' });
    } catch (err) {
      // Default to free tier
    }
  },

  async loadReport() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    this.setData({ loading: true, errorMessage: '' });

    try {
      const report = await api.getCurrentWeeklyReport();
      this.setData({
        report,
        hasData: report.has_data,
        upgradePrompt: report.upgrade_prompt || null
      });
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

  async generateReport() {
    if (this.data.isFree) {
      wx.showToast({ title: 'Pro 专享功能，请先升级', icon: 'none' });
      return;
    }

    this.setData({ generating: true });

    try {
      await api.generateWeeklyReport();
      wx.showToast({ title: '周报生成成功', icon: 'success' });
      await this.loadReport();
    } catch (err) {
      wx.showToast({ title: err.message || '生成失败', icon: 'none' });
    } finally {
      this.setData({ generating: false });
    }
  },

  goSubscription() {
    wx.navigateTo({ url: '/pages/subscription/subscription' });
  },

  goThreeDayReport() {
    wx.navigateTo({ url: '/pages/three-day-report/three-day-report' });
  }
});
