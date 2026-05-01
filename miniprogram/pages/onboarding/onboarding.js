const app = getApp();
const api = require('../../utils/api');
const auth = require('../../utils/auth');
const config = require('../../utils/config');

Page({
  data: {
    step: 1,
    goals: config.GOALS,
    selectedGoal: '',
    form: {
      gender: '',
      age: '',
      height_cm: '',
      weight_kg: '',
      activity_level: '',
      selectedAllergies: [],
      preferences: ''
    },
    allergies: config.COMMON_ALLERGIES.map(name => ({ name, selected: false })),
    activityLabels: config.ACTIVITY_LEVELS.map(l => l.label),
    activityIndex: 0,
    submitting: false,
    isBasicInfoValid: false
  },

  onLoad() {
    this.ensureLogin();
  },

  async ensureLogin() {
    if (!app.globalData.isLoggedIn) {
      try {
        const result = await auth.login();
        app.globalData.isLoggedIn = true;
        app.globalData.user = result.user;
      } catch (err) {
        wx.showToast({ title: '登录失败，请重试', icon: 'none' });
      }
    }
  },

  selectGoal(e) {
    this.setData({ selectedGoal: e.currentTarget.dataset.goal });
  },

  onFieldChange(e) {
    const { field } = e.currentTarget.dataset;
    this.setData({
      [`form.${field}`]: e.detail.value
    });
    this.updateBasicInfoValid();
  },

  selectGender(e) {
    this.setData({ 'form.gender': e.currentTarget.dataset.gender });
    this.updateBasicInfoValid();
  },

  onActivityChange(e) {
    const idx = parseInt(e.detail.value);
    this.setData({
      activityIndex: idx,
      'form.activity_level': config.ACTIVITY_LEVELS[idx].value
    });
  },

  toggleAllergy(e) {
    const allergy = e.currentTarget.dataset.allergy;
    const selected = this.data.form.selectedAllergies.slice();
    const idx = selected.indexOf(allergy);
    if (idx > -1) {
      selected.splice(idx, 1);
    } else {
      selected.push(allergy);
    }
    this.setData({
      'form.selectedAllergies': selected,
      allergies: this.data.allergies.map(item => ({
        ...item,
        selected: selected.indexOf(item.name) > -1
      }))
    });
  },

  nextStep() {
    if (this.data.step === 1 && !this.data.selectedGoal) {
      wx.showToast({ title: '请选择目标', icon: 'none' });
      return;
    }

    if (this.data.step === 2 && !this.data.isBasicInfoValid) {
      wx.showToast({ title: '请完善基本信息', icon: 'none' });
      return;
    }

    this.setData({ step: this.data.step + 1 });
    wx.pageScrollTo({ scrollTop: 0 });
  },

  prevStep() {
    this.setData({ step: this.data.step - 1 });
    wx.pageScrollTo({ scrollTop: 0 });
  },

  updateBasicInfoValid() {
    const { gender, age, height_cm, weight_kg } = this.data.form;
    this.setData({ isBasicInfoValid: Boolean(gender && age && height_cm && weight_kg) });
  },

  async submitProfile() {
    const { form, selectedGoal } = this.data;

    const profileData = {
      goal: selectedGoal,
      gender: form.gender,
      age: parseInt(form.age),
      height_cm: parseFloat(form.height_cm),
      weight_kg: parseFloat(form.weight_kg),
      activity_level: form.activity_level || config.ACTIVITY_LEVELS[0].value,
      allergies: form.selectedAllergies.length > 0 ? form.selectedAllergies : null,
      preferences: form.preferences || null
    };

    this.setData({ submitting: true });

    try {
      await api.updateUserProfile(profileData);
      app.globalData.hasProfile = true;

      wx.showToast({
        title: '设置完成！',
        icon: 'success',
        duration: 1500
      });

      setTimeout(() => {
        wx.switchTab({ url: '/pages/index/index' });
      }, 1500);
    } catch (err) {
      wx.showToast({ title: err.message || '保存失败', icon: 'none' });
    } finally {
      this.setData({ submitting: false });
    }
  }
});
