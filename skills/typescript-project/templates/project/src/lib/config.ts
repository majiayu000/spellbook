/**
 * Application configuration
 *
 * All configuration is loaded from environment variables.
 * Default values are provided for development.
 */

function getEnv(key: string, defaultValue?: string): string {
  const value = process.env[key] ?? defaultValue;
  if (value === undefined) {
    throw new Error(`Missing required environment variable: ${key}`);
  }
  return value;
}

function getEnvNumber(key: string, defaultValue: number): number {
  const value = process.env[key];
  if (value === undefined) return defaultValue;
  const num = Number(value);
  if (value.trim() === '' || !Number.isFinite(num)) {
    throw new Error(`Invalid number for environment variable: ${key}`);
  }
  return num;
}

function getPort(): number {
  const port = getEnvNumber('PORT', 3000);
  if (!Number.isInteger(port) || port < 0 || port > 65535) {
    throw new Error('PORT must be an integer between 0 and 65535');
  }
  return port;
}

function getLogLevel(): 'debug' | 'info' | 'warn' | 'error' {
  const level = getEnv('LOG_LEVEL', 'info');
  if (level === 'debug' || level === 'info' || level === 'warn' || level === 'error') {
    return level;
  }
  throw new Error('LOG_LEVEL must be debug, info, warn, or error');
}

export const config = {
  env: getEnv('NODE_ENV', 'development') as 'development' | 'staging' | 'production',
  port: getPort(),
  logLevel: getLogLevel(),

  // LiteLLM proxy configuration
  llm: {
    baseUrl: getEnv('LITELLM_URL', 'http://localhost:4000'),
    apiKey: getEnv('LITELLM_API_KEY', 'sk-1234'),
    defaultModel: getEnv('LLM_MODEL', 'gpt-4o'),
  },

  // Database (uncomment when needed)
  // db: {
  //   url: getEnv('DATABASE_URL'),
  //   poolSize: getEnvNumber('DB_POOL_SIZE', 10),
  // },

  // Redis (uncomment when needed)
  // redis: {
  //   url: getEnv('REDIS_URL', 'redis://localhost:6379'),
  // },

  isDev: getEnv('NODE_ENV', 'development') === 'development',
  isProd: getEnv('NODE_ENV', 'development') === 'production',
} as const;

export type Config = typeof config;
