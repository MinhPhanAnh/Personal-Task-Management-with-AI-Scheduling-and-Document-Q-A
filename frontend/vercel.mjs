const backend = process.env.API_ORIGIN ? new URL(process.env.API_ORIGIN) : null
if (!backend || backend.protocol !== 'https:' || backend.origin !== process.env.API_ORIGIN?.replace(/\/$/, '')) {
  throw new Error('API_ORIGIN must be the HTTPS origin of the deployed FastAPI service.')
}

export const config = {
  framework: 'vite',
  buildCommand: 'npm run build',
  outputDirectory: 'dist',
  rewrites: [{ source: '/api/:path*', destination: `${backend.origin}/api/:path*` }],
}
