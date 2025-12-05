import sys
import os
import json
from datetime import datetime

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import CrawlSource

def seed_crawlers():
    app = create_app()
    with app.app_context():
        # Define some sample crawlers
        crawlers = [
            {
                "name": "中国政府网-国务院要闻",
                "base_url": "https://www.gov.cn/yaowen/index.htm",
                "headers": {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
                },
                "params": {},
                "pagination": {
                    "type": "url_pattern",
                    "pattern": "index_{page}.htm",
                    "start_page": 0
                },
                "selectors": {
                    "list_item": ".news_box .list li",
                    "title": "h4 a",
                    "link": "h4 a",
                    "date": ".date"
                },
                "is_active": True
            },
            {
                "name": "新华网-时政",
                "base_url": "http://www.news.cn/politics/index.htm",
                "headers": {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
                },
                "params": {},
                "pagination": {
                    "type": "none"
                },
                "selectors": {
                    "list_item": ".part_right .list li",
                    "title": "a",
                    "link": "a",
                    "date": ".time"
                },
                "is_active": True
            },
            {
                "name": "人民网-时政",
                "base_url": "http://politics.people.com.cn/index.html",
                "headers": {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
                },
                "params": {},
                "pagination": {
                    "type": "none"
                },
                "selectors": {
                    "list_item": ".ej_list_box li",
                    "title": "a",
                    "link": "a",
                    "date": "i"
                },
                "is_active": True
            },
            {
                "name": "北京市人民政府-今日要闻",
                "base_url": "https://www.beijing.gov.cn/ywdt/yaowen/",
                "headers": {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
                },
                "params": {},
                "pagination": {
                    "type": "none"
                },
                "selectors": {
                    "list_item": ".list_box li",
                    "title": "a",
                    "link": "a",
                    "date": "span"
                },
                "is_active": True
            },
            {
                "name": "上海市人民政府-政务要闻",
                "base_url": "https://www.shanghai.gov.cn/nw2/nw2314/nw2315/index.html",
                "headers": {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
                },
                "params": {},
                "pagination": {
                    "type": "none"
                },
                "selectors": {
                    "list_item": "#ul_list li",
                    "title": "a",
                    "link": "a",
                    "date": ".date"
                },
                "is_active": True
            }
        ]

        count = 0
        for data in crawlers:
            # Check if exists
            if not CrawlSource.query.filter_by(name=data['name']).first():
                crawler = CrawlSource(
                    name=data['name'],
                    base_url=data['base_url'],
                    headers=json.dumps(data['headers'], ensure_ascii=False),
                    params=json.dumps(data['params'], ensure_ascii=False),
                    pagination=json.dumps(data['pagination'], ensure_ascii=False),
                    selectors=json.dumps(data['selectors'], ensure_ascii=False),
                    is_active=data['is_active']
                )
                db.session.add(crawler)
                count += 1
                print(f"Adding crawler: {data['name']}")
            else:
                print(f"Crawler already exists: {data['name']}")
        
        if count > 0:
            db.session.commit()
            print(f"Successfully added {count} crawlers.")
        else:
            print("No new crawlers added.")

if __name__ == '__main__':
    seed_crawlers()
