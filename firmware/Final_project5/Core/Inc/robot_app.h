#ifndef ROBOT_APP_H
#define ROBOT_APP_H
#include "robot_core.h"
bool robot_app_create(void);
void robot_app_state_task(void);
void robot_app_safety_task(void);
void robot_app_sensor_task(void);
void robot_app_motor_task(void);
void robot_app_comm_task(void);
void robot_app_diagnostic_task(void);
void robot_app_emergency(uint32_t faults);
void robot_app_fatal(void);
#endif
