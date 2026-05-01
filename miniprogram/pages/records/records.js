const app = getApp();
const api = require('../../utils/api');
const config = require('../../utils/config');
const notifications = require('../../utils/notifications');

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

    // Record input
    inputText: '',
    selectedMealType: 'lunch',
    recordMealTypes: [
      { value: 'breakfast', label: '早餐', icon: '☀️' },
      { value: 'lunch', label: '午餐', icon: '🌞' },
      { value: 'dinner', label: '晚餐', icon: '🌙' },
      { value: 'snack', label: '加餐', icon: '🍪' }
    ],
    submitting: false,

    // Quota
    quotaUsed: 0,
    quotaLimit: 3,
    quotaRemaining: 3,
    quotaPercent: 0,

    // Latest result
    latestResult: null,

    records: [],
    MEAL_LABELS: config.MEAL_LABELS
  },

  onShow() {
    const mealFilter = app.globalData.mealFilter;
    if (mealFilter) {
      this.setData({ activeTab: mealFilter });
      app.globalData.mealFilter = null;
    }
    this.loadQuota();
    this.loadRecords();
  },

  onPullDownRefresh() {
    Promise.all([this.loadQuota(), this.loadRecords()]).then(() => {
      wx.stopPullDownRefresh();
    });
  },

  async loadQuota() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }
    try {
      const sub = await api.getSubscriptionStatus();
      if (sub && sub.quotas && sub.quotas.food_record) {
        const quotaUsed = sub.quotas.food_record.used || 0;
        const quotaLimit = sub.quotas.food_record.limit || 3;
        this.setData({
          quotaUsed,
          quotaLimit,
          quotaRemaining: sub.quotas.food_record.remaining || 0,
          quotaPercent: quotaLimit ? Math.min(100, Math.round((quotaUsed / quotaLimit) * 100)) : 0
        });
      }
    } catch (err) {
      console.error('Failed to load quota:', err);
    }
  },

  async loadRecords() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    try {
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

  // Record input handlers
  onInputChange(e) {
    this.setData({ inputText: e.detail.value });
  },

  selectMealType(e) {
    this.setData({ selectedMealType: e.currentTarget.dataset.type });
  },

  async submitRecord() {
    const text = this.data.inputText.trim();
    if (!text) return;

    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    const mealType = this.data.selectedMealType;

    this.setData({
      inputText: '',
      submitting: true,
      latestResult: null
    });

    try {
      const result = await api.createFoodRecord(text, mealType);
      this.setData({ latestResult: this.decorateResult(result) });
      notifications.requestDietNotificationSubscribe();

      wx.showToast({
        title: result.feedback?.summary || '记录成功',
        icon: 'success',
        duration: 1500
      });

      // Refresh data
      await Promise.all([this.loadQuota(), this.loadRecords()]);
    } catch (err) {
      const msg = err.message || '记录失败';
      if (msg.includes('429') || msg.includes('次数已用完')) {
        this.setData({
          latestResult: {
            _error: 'quota_exceeded',
            _quotaLimit: this.data.quotaLimit
          }
        });
        wx.showToast({ title: '今日记录次数已用完', icon: 'none' });
      } else if (msg.includes('网络') || msg.includes('超时')) {
        this.setData({
          latestResult: {
            _error: 'network',
            _retryText: text,
            _retryMealType: mealType
          }
        });
        wx.showToast({ title: '网络异常，请重试', icon: 'none' });
      } else {
        wx.showToast({ title: msg, icon: 'none' });
      }
    } finally {
      this.setData({ submitting: false });
    }
  },

  retrySubmit() {
    const retryData = this.data.latestResult;
    if (retryData && retryData._retryText) {
      this.setData({
        inputText: retryData._retryText,
        selectedMealType: retryData._retryMealType,
        latestResult: null
      });
      this.submitRecord();
    }
  },

  dismissResult() {
    this.setData({ latestResult: null });
  },

  goDetail(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `/pages/record-detail/record-detail?id=${id}` });
  },

  goHome() {
    wx.switchTab({ url: '/pages/index/index' });
  },

  decorateResult(result) {
    const confidencePercent = Math.round((result.ai_confidence || 0) * 100);
    return {
      ...result,
      confidencePercent,
      confidenceWidth: `${confidencePercent}%`
    };
  }
});
