#pragma once
/* Host shim: logging is irrelevant for the ATT response contract. */
#include "esp_err.h"
#define ESP_LOGE(tag, ...) ((void)0)
#define ESP_LOGW(tag, ...) ((void)0)
#define ESP_LOGI(tag, ...) ((void)0)
#define ESP_LOGD(tag, ...) ((void)0)
#define ESP_LOGV(tag, ...) ((void)0)
#define ESP_EARLY_LOGE(tag, ...) ((void)0)
#define ESP_EARLY_LOGI(tag, ...) ((void)0)
#define esp_log_level_set(a, b) ((void)0)
typedef enum { ESP_LOG_NONE, ESP_LOG_ERROR, ESP_LOG_WARN, ESP_LOG_INFO, ESP_LOG_DEBUG, ESP_LOG_VERBOSE } esp_log_level_t;
#ifndef LOG_LOCAL_LEVEL
#define LOG_LOCAL_LEVEL ESP_LOG_NONE
#endif
#define ESP_LOG_LEVEL_LOCAL(level, tag, ...) ((void)0)
#define ESP_LOG_LEVEL(level, tag, ...) ((void)0)
