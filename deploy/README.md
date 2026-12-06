# Roost 배포

Roost 서버는 127.0.0.1:8765에서 실행합니다. HTTPS 리버스 프록시를 사용하는 경우 `Caddyfile`의 호스트를 지정하고 서버에서 `NOTES_PUBLIC_URL`과 `NOTES_PASSWORD_HASH`를 설정하세요. 강의여백 연결은 같은 PC에서 실행 중인 8766번 서비스로 전달합니다.

device-terminal 및 tailnet-terminal 폴더는 별도 터미널 연결에 사용하는 구성입니다.
