const app = getApp();
const api = require('../../utils/api');
const auth = require('../../utils/auth');
const config = require('../../utils/config');

const RECORD_HISTORY_KEY = 'record_history_dates';

function getConsecutiveDays() {
  const dates = wx.getStorageSync(RECORD_HISTORY_KEY) || [];
  if (dates.length === 0) return 0;

  const sorted = dates.sort();
  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;

  // Check if today is recorded
  if (sorted[sorted.length - 1] !== todayStr) return 0;

  let consecutive = 1;
  for (let i = sorted.length - 2; i >= 0; i--) {
    const prev = new Date(sorted[i]);
    const next = new Date(sorted[i + 1]);
    const diff = (next - prev) / (1000 * 60 * 60 * 24);
    if (diff === 1) {
      consecutive++;
    } else {
      break;
    }
  }
  return consecutive;
}

function trackRecordDay() {
  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
  const dates = wx.getStorageSync(RECORD_HISTORY_KEY) || [];
  if (dates[dates.length - 1] !== todayStr) {
    dates.push(todayStr);
    wx.setStorageSync(RECORD_HISTORY_KEY, dates);
  }
}

Page({
  data: {
    greeting: '',
    greetingSub: '',
    score: 0,
    hasData: false,
    inputText: '',
    selectedMealType: 'lunch',
    mealTypes: [
      { value: 'breakfast', label: '早餐', icon: '☀️' },
      { value: 'lunch', label: '午餐', icon: '🌞' },
      { value: 'dinner', label: '晚餐', icon: '🌙' },
      { value: 'snack', label: '加餐', icon: '🍪' }
    ],
    mealStatus: [
      { type: 'breakfast', label: '早餐', icon: '☀️', hasData: false, totalCal: 0, count: 0 },
      { type: 'lunch', label: '午餐', icon: '🌞', hasData: false, totalCal: 0, count: 0 },
      { type: 'dinner', label: '晚餐', icon: '🌙', hasData: false, totalCal: 0, count: 0 },
      { type: 'snack', label: '加餐', icon: '🍪', hasData: false, totalCal: 0, count: 0 }
    ],
    suggestion: '',
    loading: false,
    todayDate: '',
    failedRecords: [],
    consecutiveDays: 0,
    showPaywall: false
  },

  onShow() {
    this.setGreeting();
    this.setTodayDate();
    this.loadTodayData();
  },

  onPullDownRefresh() {
    this.loadTodayData().then(() => {
      wx.stopPullDownRefresh();
    });
  },

  setGreeting() {
    const hour = new Date().getHours();
    let greeting, sub;

    if (hour < 9) {
      greeting = '早上好 ☀️';
      sub = '记得吃早餐，开启元气一天';
    } else if (hour < 12) {
      greeting = '上午好 🌤️';
      sub = '午餐时间快到了，想好吃什么了吗？';
    } else if (hour < 14) {
      greeting = '中午好 🌞';
      sub = '午餐吃得怎么样？记录一下吧';
    } else if (hour < 18) {
      greeting = '下午好 🌤️';
      sub = '下午加餐要适量哦';
    } else if (hour < 22) {
      greeting = '晚上好 🌙';
      sub = '晚餐清淡一点，好眠一整夜';
    } else {
      greeting = '夜深了 🌙';
      sub = '早点休息，明天继续加油';
    }

    this.setData({ greeting, greetingSub: sub });
  },

  setTodayDate() {
    const now = new Date();
    const m = now.getMonth() + 1;
    const d = now.getDate();
    const weekdays = ['日', '一', '二', '三', '四', '五', '六'];
    const w = weekdays[now.getDay()];
    this.setData({ todayDate: `${m}月${d}日 星期${w}` });
  },

  async loadTodayData() {
    // Ensure authenticated
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    try {
      const data = await api.getTodayRecords();
      this.processRecords(data);
    } catch (err) {
      // Silently handle — might be no records
      this.setData({ hasData: false });
    }

    // Also try loading daily report for score/suggestions
    try {
      const now = new Date();
      const dateStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
      const report = await api.getDailyReport(dateStr);
      if (report) {
        this.setData({
          score: report.score || 0,
          suggestion: report.summary?.tomorrow_tip || ''
        });
      }
    } catch (err) {
      // Report not generated yet — that's fine
    }

    // Check consecutive recording days for paywall trigger
    const consecutive = getConsecutiveDays();
    this.setData({
      consecutiveDays: consecutive,
      showPaywall: consecutive >= 3
    });
  },

  processRecords(data) {
    const mealStatus = [
      { type: 'breakfast', label: '早餐', icon: '☀️', hasData: false, totalCal: 0, count: 0 },
      { type: 'lunch', label: '午餐', icon: '🌞', hasData: false, totalCal: 0, count: 0 },
      { type: 'dinner', label: '晚餐', icon: '🌙', hasData: false, totalCal: 0, count: 0 },
      { type: 'snack', label: '加餐', icon: '🍪', hasData: false, totalCal: 0, count: 0 }
    ];

    let hasData = false;
    const failedRecords = [];

    if (data && data.meals) {
      Object.keys(data.meals).forEach(mealType => {
        const records = data.meals[mealType];
        const status = mealStatus.find(m => m.type === mealType);
        if (status && records && records.length > 0) {
          status.hasData = true;
          status.count = records.length;
          status.totalCal = records.reduce((sum, r) => sum + (r.calories_est || 0), 0);
          hasData = true;

          // Check for records without AI analysis (failed/timeout)
          records.forEach(r => {
            if (!r.parsed_foods || r.parsed_foods.length === 0) {
              failedRecords.push(r);
            }
          });
        }
      });

      // Extract suggestion from any record's feedback
      let suggestion = '';
      Object.values(data.meals).some(records => {
        if (Array.isArray(records)) {
          return records.some(r => {
            if (r.feedback?.suggestion) {
              suggestion = r.feedback.suggestion;
              return true;
            }
            return false;
          });
        }
        return false;
      });
      if (suggestion) {
        this.setData({ suggestion });
      }
    }

    this.setData({ mealStatus, hasData, failedRecords });
  },

  onInputChange(e) {
    this.setData({ inputText: e.detail.value });
  },

  selectMealType(e) {
    this.setData({ selectedMealType: e.currentTarget.dataset.type });
  },

  async submitRecord() {
    const text = this.data.inputText.trim();
    if (!text) return;

    const mealType = this.data.selectedMealType;
    this.setData({ inputText: '', loading: true });

    try {
      const result = await api.createFoodRecord(text, mealType);

      wx.showToast({
        title: result.feedback?.summary || '记录成功',
        icon: 'success',
        duration: 1500
      });

      // Track this day for consecutive recording paywall
      trackRecordDay();

      // Reload today's data to show updated cards
      await this.loadTodayData();
    } catch (err) {
      if (err.message && err.message.includes('429')) {
        wx.showToast({ title: '今日记录次数已用完', icon: 'none' });
      } else {
        wx.showToast({ title: err.message || '记录失败', icon: 'none' });
      }
    } finally {
      this.setData({ loading: false });
    }
  },

  onMealCardTap(e) {
    // Navigate to records page filtered by meal type
    const mealType = e.currentTarget.dataset.type;
    wx.switchTab({ url: '/pages/records/records' });
    // Store filter in global data for records page
    app.globalData.mealFilter = mealType;
  },

  goSubscription() {
    wx.navigateTo({ url: '/pages/subscription/subscription' });
  },

  goThreeDayReport() {
    wx.navigateTo({ url: '/pages/three-day-report/three-day-report' });
  }
});
