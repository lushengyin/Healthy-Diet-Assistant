const config = require('./config');

function requestDietNotificationSubscribe() {
  const templateIds = [
    config.SUBSCRIBE_TEMPLATE_IDS.recordReminder,
    config.SUBSCRIBE_TEMPLATE_IDS.dailySummary,
    config.SUBSCRIBE_TEMPLATE_IDS.weeklyReport
  ].filter(Boolean);

  if (!templateIds.length || !wx.requestSubscribeMessage) {
    return Promise.resolve({});
  }

  return new Promise((resolve) => {
    wx.requestSubscribeMessage({
      tmplIds: templateIds,
      success: resolve,
      fail: resolve
    });
  });
}

module.exports = {
  requestDietNotificationSubscribe
};
