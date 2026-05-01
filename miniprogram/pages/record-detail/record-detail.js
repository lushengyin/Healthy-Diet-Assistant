const app = getApp();
const api = require('../../utils/api');
const config = require('../../utils/config');

Page({
  data: {
    record: null,
    loading: true,
    editing: false,
    editText: '',
    editMealType: 'breakfast',
    editMealTypes: [
      { value: 'breakfast', label: '早餐' },
      { value: 'lunch', label: '午餐' },
      { value: 'dinner', label: '晚餐' },
      { value: 'snack', label: '加餐' }
    ],
    showDeleteConfirm: false,
    MEAL_LABELS: config.MEAL_LABELS
  },

  onLoad(options) {
    if (options.id) {
      this.setData({ recordId: options.id });
      this.loadRecord();
    }
  },

  async loadRecord() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    this.setData({ loading: true });

    try {
      const record = await api.getFoodRecordDetail(this.data.recordId);
      const confidencePercent = Math.round((record.ai_confidence || 0) * 100);
      this.setData({
        record: {
          ...record,
          mealTypeLabel: config.MEAL_LABELS[record.meal_type] || record.meal_type,
          recordedTime: this.formatTime(record.recorded_at),
          confidencePercent,
          confidenceWidth: `${confidencePercent}%`
        },
        loading: false,
        editText: record.raw_text || '',
        editMealType: record.meal_type || 'breakfast'
      });
    } catch (err) {
      wx.showToast({ title: '加载失败', icon: 'none' });
      this.setData({ loading: false });
    }
  },

  // Edit mode
  startEdit() {
    this.setData({
      editing: true,
      editText: this.data.record.raw_text || '',
      editMealType: this.data.record.meal_type || 'breakfast'
    });
  },

  cancelEdit() {
    this.setData({ editing: false });
  },

  selectEditMealType(e) {
    this.setData({ editMealType: e.currentTarget.dataset.type });
  },

  onEditInput(e) {
    this.setData({ editText: e.detail.value });
  },

  async saveEdit() {
    const text = this.data.editText.trim();
    if (!text) return;

    try {
      const updated = await api.updateFoodRecord(this.data.recordId, {
        raw_text: text,
        meal_type: this.data.editMealType
      });
      const confidencePercent = Math.round((updated.ai_confidence || 0) * 100);

      this.setData({
        record: {
          ...updated,
          mealTypeLabel: config.MEAL_LABELS[updated.meal_type] || updated.meal_type,
          recordedTime: this.formatTime(updated.recorded_at),
          confidencePercent,
          confidenceWidth: `${confidencePercent}%`
        },
        editing: false
      });

      wx.showToast({ title: '已更新', icon: 'success' });
    } catch (err) {
      wx.showToast({ title: err.message || '更新失败', icon: 'none' });
    }
  },

  // Delete
  showDelete() {
    this.setData({ showDeleteConfirm: true });
  },

  hideDelete() {
    this.setData({ showDeleteConfirm: false });
  },

  async confirmDelete() {
    try {
      await api.deleteFoodRecord(this.data.recordId);
      wx.showToast({ title: '已删除', icon: 'success' });

      // Go back after brief delay
      setTimeout(() => {
        wx.navigateBack();
      }, 600);
    } catch (err) {
      wx.showToast({ title: err.message || '删除失败', icon: 'none' });
      this.setData({ showDeleteConfirm: false });
    }
  },

  formatTime(dateStr) {
    if (!dateStr) return '';
    const d = new Date(dateStr);
    const m = d.getMonth() + 1;
    const day = d.getDate();
    const h = String(d.getHours()).padStart(2, '0');
    const min = String(d.getMinutes()).padStart(2, '0');
    return `${m}月${day}日 ${h}:${min}`;
  }
});
