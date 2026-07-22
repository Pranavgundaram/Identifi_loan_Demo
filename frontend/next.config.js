/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Standalone output for the Docker build (infra/backend.Dockerfile-style
  // multi-stage copy) — see frontend/Dockerfile.
  output: "standalone",
};

module.exports = nextConfig;
