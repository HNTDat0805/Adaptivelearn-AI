FROM oven/bun:1-alpine

WORKDIR /app

# Copy dependency definitions
COPY package.json bun.lock* ./

# Install dependencies
RUN bun install --frozen-lockfile || bun install

# Copy application source code
COPY . ./

EXPOSE 5173

# Run development server binding to 0.0.0.0
CMD ["bun", "run", "dev", "--host", "0.0.0.0"]
