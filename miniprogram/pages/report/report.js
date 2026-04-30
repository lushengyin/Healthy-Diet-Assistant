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
      fat: 0,
      fiber: 0
    },
    tomorrowTip: null,
    scoreChange: null,
    mealSummary: null,
    mealTypes: (config.MEAL_TYPES || ['breakfast', 'lunch', 'dinner', 'snack']).map(t => ({
      type: t,
      label: (config.MEAL_LABELS || {})[t] || t,
      icon: (config.MEAL_ICONS || {})[t] || '🍽️'
    }))
  },

  onShow() {
    this.loadReport();
    this.loadSubscription();
  },

  onPullDownRefresh() {
    this.generateReport().then(() => {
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
      } else {
        this.setData({ report: null, reportDate: '' });
      }
    } catch (err) {
      // Report not available — show empty state
    }
  },

  processReport(report, dateStr) {
    const nutrition = report.nutrition || {};
    const percent = {};

    // Nutrition uses nested keys: calories.actual, calories.target, etc.
    if (nutrition.calories && nutrition.calories.target) {
      percent.calories = Math.min(100, ((nutrition.calories.actual || 0) / nutrition.calories.target) * 100);
    }
    if (nutrition.protein && nutrition.protein.target) {
      percent.protein = Math.min(100, ((nutrition.protein.actual || 0) / nutrition.protein.target) * 100);
    }
    if (nutrition.carbs && nutrition.carbs.target) {
      percent.carbs = Math.min(100, ((nutrition.carbs.actual || 0) / nutrition.carbs.target) * 100);
    }
    if (nutrition.fat && nutrition.fat.target) {
      percent.fat = Math.min(100, ((nutrition.fat.actual || 0) / nutrition.fat.target) * 100);
    }
    if (nutrition.fiber && nutrition.fiber.target) {
      percent.fiber = Math.min(100, ((nutrition.fiber.actual || 0) / nutrition.fiber.target) * 100);
    }

    // Extract tomorrow_tip and score_change from suggestions
    const suggestions = report.suggestions || [];
    const tomorrowTip = suggestions.length > 0 ? (suggestions[0].text || null) : null;
    const scoreChange = suggestions.length > 1 ? (suggestions[1].score_change ?? null) : null;

    // Structured meal summary
    const mealSummary = report.summary?.meal_summary || null;

    const [y, m, d] = dateStr.split('-');
    this.setData({
      report,
      reportDate: `${parseInt(m)}月${parseInt(d)}日`,
      nutritionPercent: percent,
      tomorrowTip,
      scoreChange,
      mealSummary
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
    wx.navigateTo({ url: '/pages/subscription/subscription' });
  },

  goWeeklyReport() {
    wx.navigateTo({ url: '/pages/weekly-report/weekly-report' });
  }
});
