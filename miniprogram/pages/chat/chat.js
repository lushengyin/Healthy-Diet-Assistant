const app = getApp();
const api = require('../../utils/api');

const SUGGESTED_QUESTIONS = [
  '我今天蛋白质吃够了吗？',
  '晚上吃什么比较健康？',
  '帮我看看最近的碳水摄入',
  '今天的热量超标了吗？',
  '减脂期外卖怎么选？'
];

Page({
  data: {
    messages: [],
    inputValue: '',
    sending: false,
    suggestedQuestions: SUGGESTED_QUESTIONS,
    scrollToView: ''
  },

  onLoad() {
    // Show welcome message
    this.setData({
      messages: [{
        role: 'ai',
        content: '你好！我是你的私人饮食教练小谷 🥗\n有什么饮食相关的问题都可以问我哦～',
        time: this.formatTime(new Date())
      }]
    });
  },

  formatTime(date) {
    const h = date.getHours().toString().padStart(2, '0');
    const m = date.getMinutes().toString().padStart(2, '0');
    return `${h}:${m}`;
  },

  onInput(e) {
    this.setData({ inputValue: e.detail.value });
  },

  async sendMessage() {
    const question = this.data.inputValue.trim();
    if (!question || this.data.sending) return;

    // Check login
    if (!app.globalData.isLoggedIn) {
      const loggedIn = await app.ensureAuth();
      if (!loggedIn) return;
    }

    const now = new Date();
    const timeStr = this.formatTime(now);

    // Add user message
    const userMsg = { role: 'user', content: question, time: timeStr };
    const messages = [...this.data.messages, userMsg];

    this.setData({
      messages,
      inputValue: '',
      sending: true,
      scrollToView: `msg-${messages.length - 1}`
    });

    // Add loading placeholder
    const loadingIdx = messages.length;
    this.setData({
      messages: [...this.data.messages, { role: 'ai', loading: true, time: '' }],
      scrollToView: `msg-${loadingIdx}`
    });

    try {
      const result = await api.aiChat(question);

      // Replace loading with actual response
      const updatedMessages = this.data.messages.slice(0, -1);
      const answer = result.answer || '小谷暂时无法回答，请稍后再试';
      const disclaimer = result.disclaimer || '';
      const displayContent = disclaimer ? `${answer}\n\n⚠️ ${disclaimer}` : answer;

      updatedMessages.push({
        role: 'ai',
        content: displayContent,
        time: this.formatTime(new Date()),
        relatedToToday: result.related_to_today || false
      });

      this.setData({
        messages: updatedMessages,
        sending: false,
        scrollToView: `msg-${updatedMessages.length - 1}`
      });
    } catch (err) {
      // Replace loading with error message
      const updatedMessages = this.data.messages.slice(0, -1);
      updatedMessages.push({
        role: 'ai',
        content: '小谷暂时无法回答，请稍后再试',
        time: this.formatTime(new Date()),
        error: true
      });

      this.setData({
        messages: updatedMessages,
        sending: false,
        scrollToView: `msg-${updatedMessages.length - 1}`
      });
    }
  },

  onConfirm() {
    this.sendMessage();
  },

  tapSuggested(e) {
    const question = e.currentTarget.dataset.question;
    this.setData({ inputValue: question });
    this.sendMessage();
  }
});
