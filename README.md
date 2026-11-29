# ClassBreak 쉬는사이

성공회대학교 학생의 시간표에서 공강을 계산하고, 활동별 이용 시간과 왕복 이동 시간을 비교해 주변 장소를 추천합니다. 추천 카드의 예상 복귀 시각은 공강 시작에 출발했을 때의 값이며 복귀 여유 10분을 포함합니다.

## 단일 HTML 실행

index.html을 브라우저에서 엽니다. 같은 요일에 수업 두 개를 입력하거나 예시 시간표를 추가한 뒤 공강과 활동을 선택합니다. 시간표는 브라우저에 저장되며, 기본 추천과 내장 OSM 지도는 오프라인에서도 작동합니다. 도보 경로선을 조회하려면 인터넷이 필요합니다.

## 서버 기능

로컬에서는 .env.example을 참고하여 .env를 만들고 python3 server.py를 실행합니다. 브라우저에서 http://localhost:8000/ 을 엽니다. 네이버 지역 검색은 페이지를 열거나 활동을 바꿀 때마다 새로 검색해 식사·카페 추천과 지도에 반영하며, 검색 결과는 HTML이나 서버에 저장하지 않습니다. 서버 없이 HTML만 열면 OSM 기본 장소로 추천합니다. ODsay는 가는 편을 조회하며, 돌아오는 편은 같은 시간이 걸린다고 가정합니다.

## Vercel

GitHub에서 이 저장소를 가져오면 vercel.json 설정을 사용합니다. 네이버 Web Dynamic Map을 표시하려면 Maps Application에서 배포 주소를 Web 서비스 URL로 등록하고 Vercel Environment Variables에 NAVER_MAP_CLIENT_ID를 등록합니다. 지도 초기화에 실패하면 내장 OSM 지도를 표시합니다. 네이버 지역 검색은 NAVER_SEARCH_CLIENT_ID와 NAVER_SEARCH_CLIENT_SECRET을 사용합니다. 대중교통 조회에는 ODSAY_API_KEY가 필요합니다. 웹 등록 방식이라면 ODsay에 등록한 배포 URI에 맞춰 ODSAY_REFERER도 설정합니다. 배포의 경로 캐시는 실행 인스턴스의 임시 저장소를 사용하므로 인스턴스가 교체되면 초기화될 수 있습니다. 이미 조회한 대중교통 경로는 transit_seed.json과 브라우저 localStorage에서 다시 사용해 ODsay 호출을 줄입니다. 학교에서 1km 이상인 장소는 대중교통 기준으로 계산합니다.

## 데이터 출처

기본 장소와 내장 지도는 OpenStreetMap 데이터를 사용합니다. 유카이도는 공개 장소 정보에서 주소와 위치를 확인해 추가했습니다. 장소 원본은 장소데이터.json에 있으며 HTML에도 포함되어 있습니다. 시설 운영 여부와 출입 조건은 방문 전에 확인하세요.

- [OpenStreetMap contributors 및 ODbL](https://www.openstreetmap.org/copyright)
- [유카이도 공개 장소 정보](https://bizsurfing.com/p/300767/%EC%9C%A0%EC%B9%B4%EC%9D%B4%EB%8F%84)
- [FOSSGIS OSRM 도보 경로 서버](https://routing.openstreetmap.de/about.html)
- [NAVER API HUB 지역 검색](https://api.ncloud-docs.com/docs/naver-api-hub-search-local)
- [ODsay LAB](https://lab.odsay.com/guide/releaseReference?platform=web)
