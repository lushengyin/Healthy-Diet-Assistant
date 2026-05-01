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
    nutritionItems: [],
    tomorrowTip: null,
    scoreChange: null,
    scoreChangeVisible: false,
    scoreChangeFlat: false,
    greetingText: '',
    mealSummary: null,
    mealSummaryGroups: [],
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
    const nutritionItems = [];

    const pushNutrition = (key, label, className, unit) => {
      const item = nutrition[key];
      if (!item) return;
      const actual = item.actual || 0;
      const target = item.target || '--';
      const value = item.target ? Math.min(100, Math.round((actual / item.target) * 100)) : 0;
      percent[key] = value;
      nutritionItems.push({
        key,
        label,
        className,
        width: `${value}%`,
        valueText: `${actual} / ${target} ${unit}`
      });
    };

    // Nutrition uses nested keys: calories.actual, calories.target, etc.
    pushNutrition('calories', '热量', '', 'kcal');
    pushNutrition('protein', '蛋白质', 'protein', 'g');
    pushNutrition('carbs', '碳水', 'carbs', 'g');
    pushNutrition('fat', '脂肪', 'fat', 'g');
    pushNutrition('fiber', '纤维', 'fiber', 'g');

    // Extract tomorrow_tip and score_change from suggestions
    const suggestions = report.suggestions || [];
    const tomorrowTip = suggestions.length > 0 ? (suggestions[0].text || null) : null;
    const scoreChange = suggestions.length > 1 ? (suggestions[1].score_change ?? null) : null;

    // Structured meal summary
    const summary = report.summary || {};
    const mealSummary = summary.meal_summary || null;
    const mealSummaryGroups = mealSummary
      ? this.data.mealTypes
        .map(item => ({
          ...item,
          foods: mealSummary[item.type] || []
        }))
        .filter(item => item.foods.length > 0)
      : [];
    const score = report.score || 0;
    const displayReport = {
      ...report,
      scoreText: report.score || '--',
      scoreRingStyle: `background: conic-gradient(var(--color-primary) ${score * 3.6}deg, #eee 0deg)`,
      hasHighlights: Boolean(report.highlights && report.highlights.length > 0),
      hasConcerns: Boolean(report.concerns && report.concerns.length > 0)
    };

    const [y, m, d] = dateStr.split('-');
    this.setData({
      report: displayReport,
      reportDate: `${parseInt(m)}月${parseInt(d)}日`,
      nutritionPercent: percent,
      nutritionItems,
      tomorrowTip,
      scoreChange,
      scoreChangeVisible: scoreChange !== null && scoreChange !== 0,
      scoreChangeFlat: scoreChange === 0,
      greetingText: summary.greeting || '',
      mealSummary,
      mealSummaryGroups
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
