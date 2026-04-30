const app = getApp();
const api = require('../../utils/api');
const config = require('../../utils/config');

Page({
  data: {
    activeTab: 'all',
    activeLabel: '全部',
    mealTypes: [
      { value: 'all', label: '全部', icon: '📋' },
      { value: 'breakfast', label: '早餐', icon: '☀️' },
      { value: 'lunch', label: '午餐', icon: '🌞' },
      { value: 'dinner', label: '晚餐', icon: '🌙' },
      { value: 'snack', label: '加餐', icon: '🍪' }
    ],
    records: []
  },

  onShow() {
    const mealFilter = app.globalData.mealFilter;
    if (mealFilter) {
      this.setData({ activeTab: mealFilter });
      app.globalData.mealFilter = null;
    }
    this.loadRecords();
  },

  async loadRecords() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    try {
      // Get today's records
      const todayData = await api.getTodayRecords();
      const records = [];

      if (todayData && todayData.meals) {
        Object.keys(todayData.meals).forEach(mealType => {
          const mealRecords = todayData.meals[mealType];
          mealRecords.forEach(r => {
            records.push({
              ...r,
              mealType,
              mealTypeLabel: config.MEAL_LABELS[mealType] || mealType,
              recordedTime: r.recorded_at
                ? new Date(r.recorded_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
                : ''
            });
          });
        });
      }

      // Sort by time descending
      records.sort((a, b) => {
        return new Date(b.recorded_at || 0) - new Date(a.recorded_at || 0);
      });

      this.setData({ records });
    } catch (err) {
      console.error('Failed to load records:', err);
    }
  },

  switchTab(e) {
    const type = e.currentTarget.dataset.type;
    const tab = this.data.mealTypes.find(t => t.value === type);
    this.setData({
      activeTab: type,
      activeLabel: tab ? tab.label : '全部'
    });
  },

  goRecord() {
    wx.switchTab({ url: '/pages/index/index' });
  }
});
