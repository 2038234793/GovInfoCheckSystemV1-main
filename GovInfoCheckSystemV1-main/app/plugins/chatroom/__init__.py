from flask import Blueprint, render_template, request, jsonify, current_app
from flask_socketio import emit, join_room, leave_room
from app import socketio
from flask_login import current_user, login_required
from datetime import datetime
import threading
import requests
import json
import uuid

chatroom_bp = Blueprint('chatroom', __name__, template_folder='templates', static_folder='static', url_prefix='/chatroom')

# Store online users and history
# Note: In a real production app, use Redis or Database
online_users = {}
chat_history = []
MAX_HISTORY = 100

SILICONFLOW_API_KEY = "sk-qnhvpfxfxwmcfqywwjmqravexflvuneiqdumqcwgeojpilyr"
SILICONFLOW_MODEL = "Qwen/Qwen2.5-7B-Instruct"

@chatroom_bp.route('/')
@login_required
def index():
    # Use current_user.username as nickname
    from app.models import SystemSetting
    system_settings = {
        'app_name': SystemSetting.get_value('app_name', 'GovInfoCheckSystem')
    }
    return render_template('chat_plugin.html', nickname=current_user.username, system_settings=system_settings)

# --- SocketIO Events ---

@socketio.on('connect', namespace='/chat')
def handle_connect():
    print(f'Client connected: {request.sid}')

@socketio.on('join_room', namespace='/chat')
def handle_join(data):
    nickname = data['nickname']
    room = 'general' # Group chat room
    join_room(room)
    
    # Map SID to User Info
    online_users[request.sid] = {'nickname': nickname, 'room': room}
    
    # Broadcast welcome
    welcome_msg = {
        'type': 'system',
        'content': f'{nickname} 加入了聊天室',
        'time': datetime.now().strftime('%H:%M')
    }
    emit('message', welcome_msg, room=room)
    
    # Update user list
    broadcast_user_list(room)
    
    # Send history
    emit('history', {'messages': chat_history})

@socketio.on('start_private_chat', namespace='/chat')
def handle_start_private_chat(data):
    to_user = data.get('to_user')
    from_user = online_users[request.sid]['nickname']
    
    # Find target user sid(s)
    target_sids = [sid for sid, info in online_users.items() if info['nickname'] == to_user]
    
    if target_sids:
        # Create a unique room ID for this pair. Sort names to ensure same ID regardless of who starts
        participants = sorted([from_user, to_user])
        room_id = f"private_{participants[0]}_{participants[1]}"
        
        join_room(room_id) # Join sender
        
        # Join target user(s) to room
        for sid in target_sids:
            # We can't force other socket to join from here easily without their context
            # But we can emit a message to them to join, or just use emit to specific SID if not using rooms
            # Using rooms is better for history and multi-tab support
            
            # In Flask-SocketIO, we can make them join if we are in their context, or use a workaround
            # Actually, we can just emit a signal to them to "please join this room" or handle it client side
            # But wait, we can use `socketio.server.enter_room(sid, room_id, namespace='/chat')` if we have access to server instance
            # Or simply emit a 'private_chat_start' event to them, and let client emit 'join_room'
            
            emit('private_chat_start', {'room': room_id, 'other_user': from_user}, room=sid)
            
        # Tell sender it's ready
        emit('private_chat_start', {'room': room_id, 'other_user': to_user})

@socketio.on('send_message', namespace='/chat')
def handle_message(data):
    nickname = data.get('nickname')
    message = data.get('message')
    room = data.get('room', 'general') # Default to general if not specified
    
    # Basic validation
    if not message:
        return

    msg = {
        'type': 'user',
        'nickname': nickname,
        'content': message,
        'time': datetime.now().strftime('%H:%M'),
        'room': room,
        'to_user': None # Could be filled for private messages logic if needed
    }
    
    # Determine recipient for private messages to set 'to_user' for UI logic
    if room.startswith('private_'):
        # room id format: private_userA_userB
        parts = room.split('_')
        if len(parts) >= 3:
             # participants are parts[1] and parts[2]
             # find who is not nickname
             msg['to_user'] = parts[2] if parts[1] == nickname else parts[1]

    # Save history (should separate history by room ideally)
    # For now, we only keep global history or need a dict for rooms
    # Let's implement a simple room-based history
    if room == 'general':
        chat_history.append(msg)
        if len(chat_history) > MAX_HISTORY:
            chat_history.pop(0)
    else:
        # We don't persist private chat history on server memory for this simple demo 
        # or we could add a simple dict if needed. 
        # For this task, let's just emit.
        pass 
        
    emit('message', msg, room=room)

    # Check for @AI command
    if '@AI' in message or '@ai' in message:
        # Remove @AI from message
        clean_msg = message.replace('@AI', '').replace('@ai', '').strip()
        if clean_msg:
            # Check if the user is asking for music (e.g., @AI 音乐)
            if clean_msg == '音乐' or clean_msg == '点歌' or clean_msg == '来首音乐':
                socketio.start_background_task(process_music_request, room)
            # Check if the user is asking for weather (e.g., @AI 天气 北京)
            elif clean_msg.startswith('天气'):
                city_name = clean_msg.replace('天气', '').strip()
                if city_name:
                    socketio.start_background_task(process_weather_request, city_name, room)
                else:
                    socketio.emit('message', {
                        'type': 'system',
                        'content': '请指定城市，例如：@AI 天气 北京',
                        'time': datetime.now().strftime('%H:%M'),
                        'room': room
                    }, room=room, namespace='/chat')
            # Check if the user is asking for movie (e.g., @AI 电影 URL)
            elif clean_msg.startswith('电影'):
                video_url = clean_msg.replace('电影', '').strip()
                if video_url:
                    process_movie_request(video_url, room)
                else:
                    socketio.emit('message', {
                        'type': 'system',
                        'content': '请提供视频链接，例如：@AI 电影 https://example.com/video',
                        'time': datetime.now().strftime('%H:%M'),
                        'room': room
                    }, room=room, namespace='/chat')
            else:
                socketio.start_background_task(process_ai_response, clean_msg, room)
    
    # Check for @音乐 command
    if message.strip() == '@音乐':
        socketio.start_background_task(process_music_request, room)
        
    # Check for @天气 command
    if message.strip().startswith('@天气'):
        city_name = message.replace('@天气', '').strip()
        if city_name:
            socketio.start_background_task(process_weather_request, city_name, room)
        else:
            # Prompt user to enter city
             socketio.emit('message', {
                'type': 'system',
                'content': '请指定城市，例如：@天气 北京',
                'time': datetime.now().strftime('%H:%M'),
                'room': room
            }, room=room, namespace='/chat')

    # Check for @电影 command
    if message.strip().startswith('@电影'):
        video_url = message.replace('@电影', '').strip()
        if video_url:
            process_movie_request(video_url, room)
        else:
            emit('message', {
                'type': 'system',
                'content': '请提供视频链接，例如：@电影 https://example.com/video',
                'time': datetime.now().strftime('%H:%M'),
                'room': room
            }, room=room)
            return

def process_movie_request(video_url, room):
    resolution_server = "https://jx.m3u8.tv/jiexi/?url="
    final_url = f"{resolution_server}{video_url}"
    
    msg = {
        'type': 'video_card',
        'nickname': '影视助手',
        'content': final_url,
        'time': datetime.now().strftime('%H:%M'),
        'room': room
    }
    
    socketio.emit('message', msg, room=room, namespace='/chat')
    
    # Save history only for general room
    if room == 'general':
        chat_history.append(msg)
        if len(chat_history) > MAX_HISTORY:
            chat_history.pop(0)

def process_weather_request(city, room):
    """Process Weather request"""
    url = "https://cn.apihz.cn/api/tianqi/tqyb.php"
    params = {
        "id": "10010469",
        "key": "ad17af3ed891d867568636d5597d9ca0",
        "place": city
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 200:
                # Extract weather info
                # Example format: "南京 — 当前天气：晴 温度：25℃ 湿度：60% 风向：西北风 3级 更新时间：12:30"
                now_info = data.get('nowinfo', {})
                weather = data.get('weather1', '未知')
                temp = now_info.get('temperature', '未知')
                humidity = now_info.get('humidity', '未知')
                wind_dir = now_info.get('windDirection', '未知')
                wind_scale = now_info.get('windScale', '未知')
                update_time = now_info.get('uptime', '').split(' ')[-1] if 'uptime' in now_info else datetime.now().strftime('%H:%M')
                
                weather_str = f"{city} — 当前天气：{weather}  温度：{temp}℃  湿度：{humidity}%  风向：{wind_dir} {wind_scale}  更新时间：{update_time}"
                
                msg = {
                    'type': 'user',
                    'nickname': '天气助手',
                    'content': weather_str,
                    'time': datetime.now().strftime('%H:%M'),
                    'room': room
                }
                
                socketio.emit('message', msg, room=room, namespace='/chat')
                
                if room == 'general':
                    chat_history.append(msg)
                    if len(chat_history) > MAX_HISTORY:
                        chat_history.pop(0)
            else:
                socketio.emit('message', {
                    'type': 'system',
                    'content': f'无法获取{city}的天气信息，请检查城市名称是否正确',
                    'time': datetime.now().strftime('%H:%M'),
                    'room': room
                }, room=room, namespace='/chat')
        else:
            socketio.emit('message', {
                'type': 'system',
                'content': '天气API请求失败',
                'time': datetime.now().strftime('%H:%M'),
                'room': room
            }, room=room, namespace='/chat')
    except Exception as e:
        print(f"Weather API Error: {e}")
        socketio.emit('message', {
            'type': 'system',
            'content': f'天气服务出错: {str(e)}',
            'time': datetime.now().strftime('%H:%M'),
            'room': room
        }, room=room, namespace='/chat')

def process_music_request(room):
    """Process Music request and send back card"""
    url = "https://v2.xxapi.cn/api/randomkuwo"
    headers = {
        'User-Agent': 'xiaoxiaoapi/1.0.0'
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 200:
                music_data = data.get('data')
                msg = {
                    'type': 'music_card',
                    'nickname': '音乐助手',
                    'content': music_data,
                    'time': datetime.now().strftime('%H:%M'),
                    'room': room
                }
                socketio.emit('message', msg, room=room, namespace='/chat')
                
                if room == 'general':
                    chat_history.append(msg)
                    if len(chat_history) > MAX_HISTORY:
                        chat_history.pop(0)
            else:
                socketio.emit('message', {
                    'type': 'system',
                    'content': '无法获取音乐数据',
                    'time': datetime.now().strftime('%H:%M'),
                    'room': room
                }, room=room, namespace='/chat')
        else:
            socketio.emit('message', {
                'type': 'system',
                'content': '音乐API请求失败',
                'time': datetime.now().strftime('%H:%M'),
                'room': room
            }, room=room, namespace='/chat')
    except Exception as e:
        print(f"Music API Error: {e}")
        socketio.emit('message', {
            'type': 'system',
            'content': f'音乐服务出错: {str(e)}',
            'time': datetime.now().strftime('%H:%M'),
            'room': room
        }, room=room, namespace='/chat')

def process_ai_response(prompt, room):
    """Process AI response in a separate thread and stream back via SocketIO"""
    print(f"Processing AI request: {prompt}")
    
    # Prepare request to SiliconFlow
    headers = {
        "Authorization": f"Bearer {SILICONFLOW_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": SILICONFLOW_MODEL,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant in a chatroom."},
            {"role": "user", "content": prompt}
        ],
        "stream": True
    }
    
    try:
        # Generate a unique ID for this AI message
        msg_id = str(uuid.uuid4())
        
        # Initial message to client to create bubble
        initial_msg = {
            'type': 'ai_stream_start',
            'nickname': 'AI助手',
            'id': msg_id,
            'time': datetime.now().strftime('%H:%M'),
            'room': room
        }
        socketio.emit('message', initial_msg, room=room, namespace='/chat')
        
        # Use sleep(0) to yield control and allow initial message to be sent
        socketio.sleep(0)

        response = requests.post(
            "https://api.siliconflow.cn/v1/chat/completions",
            headers=headers,
            json=payload,
            stream=True,
            timeout=60
        )
        
        full_content = ""
        
        if response.status_code == 200:
            for line in response.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    if line.startswith('data: '):
                        data_str = line[6:]
                        if data_str == '[DONE]':
                            break
                        try:
                            data_json = json.loads(data_str)
                            if 'choices' in data_json and len(data_json['choices']) > 0:
                                delta = data_json['choices'][0]['delta']
                                if 'content' in delta:
                                    content = delta['content']
                                    full_content += content
                                    # Stream chunk
                                    socketio.emit('ai_stream_chunk', {
                                        'id': msg_id,
                                        'content': content
                                    }, room=room, namespace='/chat')
                        except json.JSONDecodeError:
                            pass
        else:
            socketio.emit('ai_stream_chunk', {
                'id': msg_id,
                'content': f"Error: {response.status_code} - {response.text}"
            }, room=room, namespace='/chat')
            
        # Save full message to history
        ai_msg_final = {
            'type': 'user', # Treat as user message for history
            'nickname': 'AI助手',
            'content': full_content,
            'time': datetime.now().strftime('%H:%M')
        }
        chat_history.append(ai_msg_final)
        if len(chat_history) > MAX_HISTORY:
            chat_history.pop(0)
            
    except Exception as e:
        print(f"AI Error: {e}")
        socketio.emit('message', {
            'type': 'system',
            'content': f'AI服务暂时不可用: {str(e)}',
            'time': datetime.now().strftime('%H:%M')
        }, room=room, namespace='/chat')

@socketio.on('disconnect', namespace='/chat')
def handle_disconnect():
    if request.sid in online_users:
        user_info = online_users.pop(request.sid)
        nickname = user_info['nickname']
        room = user_info['room']
        
        leave_msg = {
            'type': 'system',
            'content': f'{nickname} 离开了聊天室',
            'time': datetime.now().strftime('%H:%M')
        }
        emit('message', leave_msg, room=room)
        broadcast_user_list(room)

def broadcast_user_list(room):
    # Filter users in the room
    users = [u['nickname'] for u in online_users.values() if u['room'] == room]
    # Unique users (if multiple tabs open)
    users = list(set(users))
    emit('update_users', {'users': users}, room=room, namespace='/chat')
