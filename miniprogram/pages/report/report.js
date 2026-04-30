const app = getApp();
const api = require('../../utils/api');
const config = require('../../utils/config');

Page({
  data: {
    report: null,
    reportDate: '',
    generating: false,
    isFree: true,
    nutritionPercent: {
      calories: 0,
      protein: 0,
      carbs: 0,
      fat: 0
    }
  },

  onShow() {
    this.loadReport();
    this.loadSubscription();
  },

  onPullDownRefresh() {
    this.loadReport().then(() => {
      wx.stopPullDownRefresh();
    });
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

    const now = new Date();
    const dateStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;

    try {
      const report = await api.getDailyReport(dateStr);
      if (report) {
        this.processReport(report, dateStr);
      }
    } catch (err) {
      // Report not available — show empty state
    }
  },

  processReport(report, dateStr) {
    // Calculate nutrition percentages
    const nutrition = report.nutrition || {};
    const percent = {};
    if (nutrition.calories_target) {
      percent.calories = Math.min(100, ((nutrition.calories_actual || 0) / nutrition.calories_target) * 100);
      percent.protein = Math.min(100, ((nutrition.protein_actual || 0) / (nutrition.protein_target || 1)) * 100);
      percent.carbs = Math.min(100, ((nutrition.carbs_actual || 0) / (nutrition.carbs_target || 1)) * 100);
      percent.fat = Math.min(100, ((nutrition.fat_actual || 0) / (nutrition.fat_target || 1)) * 100);
    }

    const [y, m, d] = dateStr.split('-');
    this.setData({
      report,
      reportDate: `${m}月${d}日`,
      nutritionPercent: percent
    });
  },

  async generateReport() {
    this.setData({ generating: true });

    try {
      await api.generateDailyReport();
      wx.showToast({ title: '报告生成成功', icon: 'success' });
      await this.loadReport();
    } catch (err) {
      wx.showToast({ title: err.message || '生成失败', icon: 'none' });
    } finally {
      this.setData({ generating: false });
    }
  },

  goSubscription() {
    wx.navigateTo({ url: '/pages/profile/profile' });
  }
});
