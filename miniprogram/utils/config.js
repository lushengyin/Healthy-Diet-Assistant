const config = {
  // Set to true during local development to bypass WeChat login
  DEV_MODE: true,

  // API base URL — change to production URL before release
  API_BASE_URL: 'http://localhost:8000/api/v1',

  // Storage keys
  STORAGE_KEYS: {
    TOKEN: 'auth_token',
    USER_INFO: 'user_info',
    USER_PROFILE: 'user_profile',
    IS_NEW_USER: 'is_new_user'
  },

  // Meal types
  MEAL_TYPES: ['breakfast', 'lunch', 'dinner', 'snack'],
  MEAL_LABELS: {
    breakfast: '早餐',
    lunch: '午餐',
    dinner: '晚餐',
    snack: '加餐'
  },
  MEAL_ICONS: {
    breakfast: '☀️',
    lunch: '🌞',
    dinner: '🌙',
    snack: '🍪'
  },

  // Goals
  GOALS: [
    { value: 'lose_fat', label: '减脂', icon: '🔥', desc: '科学减重，告别外卖肥' },
    { value: 'gain_muscle', label: '增肌', icon: '💪', desc: '增加肌肉，塑造线条' },
    { value: 'maintain', label: '维持体重', icon: '⚖️', desc: '保持现状，稳定健康' },
    { value: 'healthy_diet', label: '改善健康', icon: '🥗', desc: '均衡营养，吃出健康' }
  ],

  // Activity levels
  ACTIVITY_LEVELS: [
    { value: 'sedentary', label: '久坐少动' },
    { value: 'lightly_active', label: '轻度活动 (1-2次/周)' },
    { value: 'moderately_active', label: '中度活动 (3-5次/周)' },
    { value: 'very_active', label: '高度活跃 (6-7次/周)' },
    { value: 'extra_active', label: '专业运动' }
  ],

  // Common allergies
  COMMON_ALLERGIES: ['牛奶', '鸡蛋', '花生', '坚果', '大豆', '小麦', '海鲜', '芝麻'],

  // Plan pricing
  PLAN_PRICES: {
    monthly: { price: '¥19.9', period: '月', label: '月度会员' },
    yearly: { price: '¥99', period: '年', label: '年度会员' }
  },

  // Fill these with WeChat subscribe message template IDs before release.
  SUBSCRIBE_TEMPLATE_IDS: {
    recordReminder: '',
    dailySummary: '',
    weeklyReport: ''
  }
};

module.exports = config;
