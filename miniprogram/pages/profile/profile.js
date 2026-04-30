const app = getApp();
const api = require('../../utils/api');
const auth = require('../../utils/auth');
const config = require('../../utils/config');

Page({
  data: {
    userInfo: {},
    profile: {},
    plan: 'free',
    expiresAt: '',
    quotas: null,
    goalLabel: ''
  },

  onShow() {
    this.loadData();
  },

  async loadData() {
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    try {
      const [profile, subStatus] = await Promise.all([
        api.getUserProfile(),
        api.getSubscriptionStatus()
      ]);

      const goal = config.GOALS.find(g => g.value === profile.profile?.goal);

      this.setData({
        userInfo: {
          nickname: profile.nickname,
          avatar_url: profile.avatar_url
        },
        profile: profile.profile || {},
        plan: subStatus.plan || 'free',
        expiresAt: subStatus.expires_at
          ? new Date(subStatus.expires_at).toLocaleDateString('zh-CN')
          : '',
        quotas: subStatus.quotas || null,
        goalLabel: goal ? `${goal.icon} ${goal.label}` : '未设置目标'
      });
    } catch (err) {
      console.error('Failed to load profile:', err);
    }
  },

  goEditProfile() {
    wx.navigateTo({ url: '/pages/onboarding/onboarding' });
  },

  goSubscription() {
    // Will be fully implemented in US-011
    wx.showToast({ title: '会员中心即将上线', icon: 'none' });
  },

  goAbout() {
    wx.showModal({
      title: '关于小谷',
      content: '小谷饮食教练 — AI驱动的饮食记录与改善工具。通过一句话记录饮食，AI自动解析营养，帮助外卖党吃得更健康。',
      showCancel: false
    });
  },

  handleLogout() {
    wx.showModal({
      title: '退出登录',
      content: '确定要退出登录吗？退出后需重新授权。',
      success: (res) => {
        if (res.confirm) {
          auth.logout();
          app.globalData.isLoggedIn = false;
          app.globalData.hasProfile = false;
          app.globalData.user = null;
          app.globalData.profile = null;
          wx.reLaunch({ url: '/pages/onboarding/onboarding' });
        }
      }
    });
  }
});
