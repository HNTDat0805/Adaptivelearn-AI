#!/usr/bin/env bash
# ==============================================================================
# AdaptiveLearn AI — Post-Deployment Smoke Verification Test
# ==============================================================================
# Usage:
#   ./deploy/smoke-test.sh [BASE_URL] [EMAIL] [PASSWORD] [--insecure]
#
# Examples:
#   ./deploy/smoke-test.sh http://localhost:8080 admin@example.org secret_pass
#   ./deploy/smoke-test.sh https://learn.example.org admin@example.org secret_pass
# ==============================================================================
set -euo pipefail

BASE_URL="${1:-http://localhost:80}"
EMAIL="${2:-}"
PASSWORD="${3:-}"
INSECURE_FLAG=""

for arg in "$@"; do
    if [[ "${arg}" == "--insecure" || "${arg}" == "-k" ]]; then
        INSECURE_FLAG="-k"
    fi
done

CURL_CMD="curl -s -S ${INSECURE_FLAG}"

echo "================================================================================"
echo "AdaptiveLearn AI: Post-Deployment Smoke Test"
echo "Target Base URL: ${BASE_URL}"
echo "Timestamp:       $(date -u +"%Y-%m-%d %H:%M:%SZ")"
echo "================================================================================"

PASSED_COUNT=0
FAILED_COUNT=0

log_pass() {
    echo "  [PASS] $1"
    PASSED_COUNT=$((PASSED_COUNT + 1))
}

log_fail() {
    echo "  [FAIL] $1: $2"
    FAILED_COUNT=$((FAILED_COUNT + 1))
}

# ------------------------------------------------------------------------------
# 1. Gateway & Frontend Root Shell (GET /)
# ------------------------------------------------------------------------------
echo ""
echo "--> 1. Testing Gateway & Frontend Root Route (GET /)..."
HTTP_CODE=$(${CURL_CMD} -o /tmp/smoke_index.html -w "%{http_code}" "${BASE_URL}/" || echo "000")
if [ "${HTTP_CODE}" = "200" ]; then
    if grep -qi "<html" /tmp/smoke_index.html; then
        log_pass "GET / returned HTTP 200 and valid HTML document shell"
    else
        log_fail "GET /" "Response missing HTML tag"
    fi
else
    log_fail "GET /" "Expected HTTP 200, got ${HTTP_CODE}"
fi

# ------------------------------------------------------------------------------
# 2. Liveness Probe (GET /health)
# ------------------------------------------------------------------------------
echo ""
echo "--> 2. Testing Application Liveness Probe (GET /health)..."
RESP_HEALTH=$(${CURL_CMD} -w "\n%{http_code}" "${BASE_URL}/health" || echo "ERROR\n000")
HTTP_CODE=$(echo "${RESP_HEALTH}" | tail -n1)
BODY_HEALTH=$(echo "${RESP_HEALTH}" | sed '$d')

if [ "${HTTP_CODE}" = "200" ]; then
    STATUS=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('status', ''))" <<< "${BODY_HEALTH}" 2>/dev/null || echo "")
    VERSION=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('version', ''))" <<< "${BODY_HEALTH}" 2>/dev/null || echo "")
    ENV=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('environment', ''))" <<< "${BODY_HEALTH}" 2>/dev/null || echo "")
    if [ "${STATUS}" = "healthy" ]; then
        log_pass "GET /health returned HTTP 200 [status: healthy, version: ${VERSION}, env: ${ENV}]"
    else
        log_fail "GET /health" "Status is not healthy (${BODY_HEALTH})"
    fi
else
    log_fail "GET /health" "Expected HTTP 200, got ${HTTP_CODE}"
fi

# ------------------------------------------------------------------------------
# 3. Readiness Probe (GET /ready)
# ------------------------------------------------------------------------------
echo ""
echo "--> 3. Testing Subsystem Readiness Probe (GET /ready)..."
RESP_READY=$(${CURL_CMD} -w "\n%{http_code}" "${BASE_URL}/ready" || echo "ERROR\n000")
HTTP_CODE=$(echo "${RESP_READY}" | tail -n1)
BODY_READY=$(echo "${RESP_READY}" | sed '$d')

if [ "${HTTP_CODE}" = "200" ]; then
    STATUS=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('status', ''))" <<< "${BODY_READY}" 2>/dev/null || echo "")
    DB_STATUS=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('components', {}).get('database', {}).get('status', ''))" <<< "${BODY_READY}" 2>/dev/null || echo "")
    REDIS_STATUS=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('components', {}).get('redis', {}).get('status', ''))" <<< "${BODY_READY}" 2>/dev/null || echo "")
    
    if [ "${STATUS}" = "ready" ] || [ "${STATUS}" = "degraded" ]; then
        log_pass "GET /ready returned HTTP 200 [overall: ${STATUS}, db: ${DB_STATUS}, redis: ${REDIS_STATUS}]"
    else
        log_fail "GET /ready" "Unexpected status: ${STATUS}"
    fi
else
    log_fail "GET /ready" "Expected HTTP 200, got ${HTTP_CODE} (${BODY_READY})"
fi

# ------------------------------------------------------------------------------
# 4. Security Headers Verification
# ------------------------------------------------------------------------------
echo ""
echo "--> 4. Testing HTTP Security Headers..."
HEADERS=$(${CURL_CMD} -I "${BASE_URL}/health" 2>/dev/null || echo "")
if echo "${HEADERS}" | grep -qi "X-Content-Type-Options: nosniff"; then
    log_pass "X-Content-Type-Options: nosniff header verified"
else
    log_fail "Security Headers" "Missing X-Content-Type-Options header"
fi

if echo "${HEADERS}" | grep -qi "X-Frame-Options: DENY"; then
    log_pass "X-Frame-Options: DENY header verified"
else
    log_fail "Security Headers" "Missing X-Frame-Options header"
fi

# ------------------------------------------------------------------------------
# 5. Authentication Flow (POST /api/v1/auth/login)
# ------------------------------------------------------------------------------
if [ -n "${EMAIL}" ] && [ -n "${PASSWORD}" ]; then
    echo ""
    echo "--> 5. Testing Authentication Flow (Login as ${EMAIL})..."
    LOGIN_PAYLOAD=$(python3 -c "import json, sys; print(json.dumps({'email': sys.argv[1], 'password': sys.argv[2]}))" "${EMAIL}" "${PASSWORD}")
    
    RESP_LOGIN=$(${CURL_CMD} -H "Content-Type: application/json" -d "${LOGIN_PAYLOAD}" -w "\n%{http_code}" "${BASE_URL}/api/v1/auth/login" || echo "ERROR\n000")
    HTTP_CODE=$(echo "${RESP_LOGIN}" | tail -n1)
    BODY_LOGIN=$(echo "${RESP_LOGIN}" | sed '$d')

    if [ "${HTTP_CODE}" = "200" ]; then
        ACCESS_TOKEN=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('access_token', ''))" <<< "${BODY_LOGIN}" 2>/dev/null || echo "")
        if [ -n "${ACCESS_TOKEN}" ]; then
            log_pass "POST /api/v1/auth/login succeeded; access token issued"
            
            # Test /api/v1/auth/me
            echo ""
            echo "--> 6. Testing Authenticated Identity (GET /api/v1/auth/me)..."
            RESP_ME=$(${CURL_CMD} -H "Authorization: Bearer ${ACCESS_TOKEN}" -w "\n%{http_code}" "${BASE_URL}/api/v1/auth/me" || echo "ERROR\n000")
            HTTP_CODE_ME=$(echo "${RESP_ME}" | tail -n1)
            BODY_ME=$(echo "${RESP_ME}" | sed '$d')
            
            if [ "${HTTP_CODE_ME}" = "200" ]; then
                ME_EMAIL=$(python3 -c "import json, sys; print(json.loads(sys.stdin.read()).get('email', ''))" <<< "${BODY_ME}" 2>/dev/null || echo "")
                if [ "${ME_EMAIL}" = "${EMAIL}" ]; then
                    log_pass "GET /api/v1/auth/me verified user identity (${ME_EMAIL})"
                else
                    log_fail "GET /api/v1/auth/me" "Email mismatch: expected ${EMAIL}, got ${ME_EMAIL}"
                fi
            else
                log_fail "GET /api/v1/auth/me" "Expected HTTP 200, got ${HTTP_CODE_ME}"
            fi

            # Test Course Catalog
            echo ""
            echo "--> 7. Testing Course Catalog Query (GET /api/v1/courses)..."
            HTTP_CODE_COURSES=$(${CURL_CMD} -H "Authorization: Bearer ${ACCESS_TOKEN}" -o /dev/null -w "%{http_code}" "${BASE_URL}/api/v1/courses" || echo "000")
            if [ "${HTTP_CODE_COURSES}" = "200" ]; then
                log_pass "GET /api/v1/courses returned HTTP 200"
            else
                log_fail "GET /api/v1/courses" "Expected HTTP 200, got ${HTTP_CODE_COURSES}"
            fi
        else
            log_fail "POST /api/v1/auth/login" "Missing access_token in response"
        fi
    else
        log_fail "POST /api/v1/auth/login" "Expected HTTP 200, got ${HTTP_CODE} (${BODY_LOGIN})"
    fi
else
    echo ""
    echo "--> 5. Skipping Authentication Flow test (no EMAIL/PASSWORD provided)"
fi

# ------------------------------------------------------------------------------
# Final Summary
# ------------------------------------------------------------------------------
echo ""
echo "================================================================================"
echo "Smoke Test Summary: ${PASSED_COUNT} passed, ${FAILED_COUNT} failed"
echo "================================================================================"

if [ ${FAILED_COUNT} -eq 0 ]; then
    echo "RESULT: SMOKE TEST PASSED"
    exit 0
else
    echo "RESULT: SMOKE TEST FAILED"
    exit 1
fi
