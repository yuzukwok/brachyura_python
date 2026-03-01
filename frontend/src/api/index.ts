import request from './request'

// Auth
export const login = (data: { username: string; password: string }) => request.post('/login', data)
export const getMe = () => request.get('/me')

// Users
export const getUsers = (params?: any) => request.get('/users', { params })
export const createUser = (data: any) => request.post('/users', data)
export const updateUser = (id: number, data: any) => request.put(`/users/${id}`, data)
export const deleteUser = (id: number) => request.delete(`/users/${id}`)

// Projects
export const getProjects = (params?: any) => request.get('/projects', { params })
export const getProject = (id: number) => request.get(`/projects/${id}`)
export const createProject = (data: any) => request.post('/projects', data)
export const updateProject = (id: number, data: any) => request.put(`/projects/${id}`, data)
export const deleteProject = (id: number) => request.delete(`/projects/${id}`)

// Spiders
export const getSpiders = (params?: any) => request.get('/spiders', { params })
export const getSpider = (id: number) => request.get(`/spiders/${id}`)
export const createSpider = (data: any) => request.post('/spiders', data)
export const updateSpider = (id: number, data: any) => request.put(`/spiders/${id}`, data)
export const deleteSpider = (id: number) => request.delete(`/spiders/${id}`)
export const runSpider = (id: number) => request.post(`/spiders/${id}/run`)
export const uploadSpiderFiles = (id: number, file: File) => {
  const fd = new FormData()
  fd.append('file', file)
  return request.post(`/spiders/${id}/upload`, fd)
}
export const getSpiderFiles = (id: number) => request.get(`/spiders/${id}/files`)
export const getSpiderFile = (id: number, path: string) => request.get(`/spiders/${id}/files/${path}`)
export const saveSpiderFile = (id: number, path: string, content: string) =>
  request.put(`/spiders/${id}/files/${path}`, { content })

// Tasks
export const getTasks = (params?: any) => request.get('/tasks', { params })
export const getTask = (id: number) => request.get(`/tasks/${id}`)
export const createTask = (data: any) => request.post('/tasks', data)
export const cancelTask = (id: number) => request.post(`/tasks/${id}/cancel`)
export const deleteTask = (id: number) => request.delete(`/tasks/${id}`)
export const getTaskLogs = (id: number, params?: any) => request.get(`/tasks/${id}/logs`, { params })
export const getTaskResults = (id: number, params?: any) => request.get(`/tasks/${id}/results`, { params })
export const exportTaskCSV = (id: number) => request.get(`/tasks/${id}/export`, { responseType: 'blob' })
export const exportTaskExcel = (id: number) => request.get(`/tasks/${id}/export/excel`, { responseType: 'blob' })
export const runTaskETL = (id: number, data: any) => request.post(`/tasks/${id}/etl`, data)

// Schedules
export const getSchedules = (params?: any) => request.get('/schedules', { params })
export const getSchedule = (id: number) => request.get(`/schedules/${id}`)
export const createSchedule = (data: any) => request.post('/schedules', data)
export const updateSchedule = (id: number, data: any) => request.put(`/schedules/${id}`, data)
export const enableSchedule = (id: number) => request.post(`/schedules/${id}/enable`)
export const disableSchedule = (id: number) => request.post(`/schedules/${id}/disable`)
export const deleteSchedule = (id: number) => request.delete(`/schedules/${id}`)

// Proxies
export const getProxies = (params?: any) => request.get('/proxies', { params })
export const createProxy = (data: any) => request.post('/proxies', data)
export const updateProxy = (id: number, data: any) => request.put(`/proxies/${id}`, data)
export const deleteProxy = (id: number) => request.delete(`/proxies/${id}`)
export const importProxies = (data: { proxies: string[] }) => request.post('/proxies/import', data)
export const checkProxies = () => request.post('/proxies/check')
export const fetchProxies = () => request.post('/proxies/fetch')

// Stats
export const getStatsOverview = () => request.get('/stats/overview')
export const getStatsDailyTasks = (days?: number) => request.get('/stats/tasks/daily', { params: { days } })

// System
export const getSystemInfo = () => request.get('/system-info')
export const getSettings = () => request.get('/settings')
export const updateSetting = (key: string, value: any) => request.put(`/settings/${key}`, { value })

// AI Spider
export const aiAnalyze = (data: { target_url: string }) =>
  request.post('/ai/analyze', data)
export const aiGenerate = (data: { target_url: string; requirement: string; spider_type?: string }) =>
  request.post('/ai/generate', data)
export const aiTest = (data: { code: string; target_url: string }) =>
  request.post('/ai/test', data)
export const aiSave = (data: { name: string; code: string; project_id?: number; description?: string }) =>
  request.post('/ai/save', data)

// Health
export const healthCheck = () => request.get('/health')

// Notifications
export const getNotificationConfig = () => request.get('/notifications/config')
export const updateNotificationConfig = (data: any) => request.put('/notifications/config', data)
export const testNotification = (data: any) => request.post('/notifications/test', data)

// Spider ETL Config
export const getSpiderETLConfig = (spiderId: number) => request.get(`/spiders/${spiderId}/etl-config`)
export const updateSpiderETLConfig = (spiderId: number, data: any) => request.put(`/spiders/${spiderId}/etl-config`, data)

// Accounts
export const getAccounts = (params?: any) => request.get('/accounts', { params })
export const getAccount = (id: number) => request.get(`/accounts/${id}`)
export const createAccount = (data: any) => request.post('/accounts', data)
export const updateAccount = (id: number, data: any) => request.put(`/accounts/${id}`, data)
export const deleteAccount = (id: number) => request.delete(`/accounts/${id}`)
export const markAccountExpired = (id: number) => request.post(`/accounts/${id}/mark-expired`)
