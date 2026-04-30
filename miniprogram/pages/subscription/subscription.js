const app = getApp();
const api = require('../../utils/api');
const config = require('../../utils/config');

Page({
  data: {
    plan: 'free',
    expiresAt: '',
    quotas: null,
    selectedPlan: 'monthly',
    planCards: [
      {
        value: 'monthly',
        label: '月度会员',
        price: '¥19.9',
        period: '/月',
        originalPrice: '',
        badge: '',
        amountCents: 1990
      },
      {
        value: 'yearly',
        label: '年度会员',
        price: '¥99',
        period: '/年',
        originalPrice: '¥239',
        badge: '省 ¥140',
        amountCents: 9900
      }
    ],
    featureComparison: [
      { feature: '饮食记录', free: '3条/天', pro: '无限', freeIcon: '', proIcon: '✅' },
      { feature: 'AI 饮食对话', free: '1次/天', pro: '20次/天', freeIcon: '', proIcon: '✅' },
      { feature: '饮食历史', free: '3天', pro: '无限', freeIcon: '', proIcon: '✅' },
      { feature: '每日营养报告', free: '基础版', pro: '完整版', freeIcon: '', proIcon: '✅' },
      { feature: '周报分析', free: '', pro: '✓', freeIcon: '✗', proIcon: '✅' },
      { feature: '3日趋势诊断', free: '', pro: '✓', freeIcon: '✗', proIcon: '✅' },
      { feature: '智能食谱推荐', free: '', pro: '✓', freeIcon: '✗', proIcon: '✅' }
    ],
    paying: false,
    paySuccess: false,
    payError: ''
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
      const subStatus = await api.getSubscriptionStatus();

      this.setData({
        plan: subStatus.plan || 'free',
        expiresAt: subStatus.expires_at
          ? new Date(subStatus.expires_at).toLocaleDateString('zh-CN')
          : '',
        quotas: subStatus.quotas || null
      });
    } catch (err) {
      console.error('Failed to load subscription:', err);
    }
  },

  selectPlan(e) {
    this.setData({ selectedPlan: e.currentTarget.dataset.plan });
  },

  async handleUpgrade() {
    if (this.data.paying) return;

    const plan = this.data.selectedPlan;
    this.setData({ paying: true, payError: '' });

    try {
      // Step 1: Create payment order on backend
      const order = await api.createPaymentOrder(plan);

      if (!order.prepay_id) {
        throw new Error('无法创建支付订单，请稍后重试');
      }

      // Step 2: Trigger WeChat payment
      const payResult = await new Promise((resolve, reject) => {
        wx.requestPayment({
          timeStamp: order.time_stamp,
          nonceStr: order.nonce_str,
          package: order.package,
          signType: order.sign_type,
          paySign: order.pay_sign,
          success: () => resolve(true),
          fail: (err) => reject(err)
        });
      });

      // Step 3: Payment success
      this.setData({ paySuccess: true });
      wx.showToast({ title: '开通成功！', icon: 'success', duration: 2000 });

      // Reload subscription status
      setTimeout(() => {
        this.loadData();
        this.setData({ paySuccess: false });
      }, 2500);
    } catch (err) {
      if (err && err.errMsg && err.errMsg.includes('cancel')) {
        this.setData({ payError: '支付已取消' });
      } else if (err && err.errMsg) {
        this.setData({ payError: '支付失败，请稍后重试' });
      } else {
        this.setData({ payError: err.message || '支付失败，请稍后重试' });
      }
    } finally {
      this.setData({ paying: false });
    }
  },

  dismissPayError() {
    this.setData({ payError: '' });
  }
});
