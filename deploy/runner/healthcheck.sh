#!/bin/bash
set -euo pipefail
cd /api
source /api/scripts/load-config
# Token stays in the environment, never in command arguments or health output.
exec ruby -rnet/http -rjson -e '
  begin
    uri = URI("http://127.0.0.1:2358/languages")
    request = Net::HTTP::Get.new(uri)
    request[ENV.fetch("AUTHN_HEADER")] = ENV.fetch("AUTHN_TOKEN")
    response = Net::HTTP.start(uri.hostname, uri.port, open_timeout: 2, read_timeout: 3) { |http| http.request(request) }
    exit(response.code == "200" && JSON.parse(response.body).is_a?(Array) ? 0 : 1)
  rescue StandardError
    exit 1
  end
'
