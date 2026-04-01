#!/usr/bin/env python3
"""
YouTube视频全自动处理流水线
下载音频 → Groq Whisper转录 → Llama总结 → 输出Markdown

用法: python3 youtube_pipeline.py <YouTube链接>
"""

import sys
import os
import re
from dotenv import load_dotenv
from groq import Groq
import yt_dlp

# 加载环境变量
load_dotenv()

# ============================================================
# 统一配置 Groq API Key (转录和总结共用)
# 从 .env 文件或环境变量读取
# ============================================================
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# 临时文件路径
AUDIO_FILE = "/tmp/audio.mp3"
# ============================================================


import os
import re
from groq import Groq
import yt_dlp


def get_save_path():
    """获取并创建存储路径"""
    # 直接使用固定路径 /home/cummins45/桌面/个人笔记
    save_path = "/home/cummins45/桌面/个人笔记"
    
    # 如果路径不存在则创建
    os.makedirs(save_path, exist_ok=True)
    print(f"存储路径: {save_path}")
    return save_path


def sanitize_filename(filename):
    """过滤文件名中的非法字符"""
    # 替换Windows/Linux不允许的字符
    illegal_chars = r'[<>:"/\\|?*]'
    safe_name = re.sub(illegal_chars, '_', filename)
    # 限制文件名长度
    if len(safe_name) > 200:
        safe_name = safe_name[:200]
    return safe_name.strip()


def get_video_title(video_url):
    """使用yt-dlp获取视频标题"""
    print("正在获取视频标题...")
    
    ydl_opts = {'quiet': True, 'no_warnings': True}
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(video_url, download=False)
        title = info.get('title', 'video')
    
    print(f"视频标题: {title}")
    return title


def download_audio(video_url):
    """下载YouTube视频的纯音频（最小体积格式）"""
    print("步骤一：正在下载YouTube音频...")
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': '/tmp/audio.%(ext)s',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '64',  # 最低音质，最小体积
        }],
        'quiet': True,
        'no_warnings': True,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([video_url])
    
    print(f"音频已下载到: {AUDIO_FILE}")
    return AUDIO_FILE


def transcribe_audio(audio_path):
    """使用Groq Whisper转录音频"""
    print("步骤二：正在转录音频...")
    
    client = Groq(api_key=GROQ_API_KEY)
    
    with open(audio_path, "rb") as file:
        response = client.audio.transcriptions.create(
            model="whisper-large-v3",
            file=file,
            response_format="json",
            language="zh",
            prompt="这是一段带有标点符号、逻辑清晰的中文视频字幕。"
        )
    
    transcript = response.text
    
    # 自动分段处理
    transcript = format_transcript(transcript)
    
    print(f"转录完成！字数: {len(transcript)}")
    return transcript


def format_transcript(text):
    """自动分段处理：在句号、问号、感叹号后添加换行"""
    import re
    
    # 在 。？！ 后添加换行符（每3-4句一段）
    # 匹配这些标点符号后面的内容
    text = re.sub(r'([。？！])', r'\1\n\n', text)
    
    # 合并过短的行，避免出现单句成段
    lines = text.split('\n')
    formatted_lines = []
    buffer = ""
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        buffer += line + " "
        # 每累积约3-4句内容再添加一个换行
        if buffer.count('。') + buffer.count('？') + buffer.count('！') >= 3:
            formatted_lines.append(buffer.strip())
            buffer = ""
    
    # 处理最后剩余的内容
    if buffer.strip():
        formatted_lines.append(buffer.strip())
    
    return '\n\n'.join(formatted_lines)


def summarize_text(transcript):
    """使用Groq Llama模型总结文本"""
    print("步骤三：正在生成AI总结...")
    
    client = Groq(api_key=GROQ_API_KEY)
    
    summary_prompt = f"""你是一个专业的视频内容总结助手。请仔细阅读以下YouTube视频的完整转录文本，然后生成一个结构化、内容充实的总结。

要求：
0. 无论这段逐字稿的原始语言是什么（如英文），请务必使用**简体中文**来输出最终的【视频核心总结】。请确保中文翻译准确、流畅，并符合中国人的阅读习惯。
1. 先用简洁的语言概括视频的核心主题和主要观点（1-2段话）
2. 列出3-5个最重要的核心要点
3. 对每个要点进行适当的解释和展开
4. 最后给出视频的结论或作者的核心立场

转录文本如下：
{transcript}

请生成总结："""
    
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": "你是一个专业的视频内容总结助手，擅长提取关键信息并生成清晰有条理的总结。无论这段逐字稿的原始语言是什么（如英文），请务必使用**简体中文**来输出最终的【视频核心总结】。请确保中文翻译准确、流畅，并符合中国人的阅读习惯。"},
            {"role": "user", "content": summary_prompt}
        ],
        temperature=0.5,
        max_tokens=4000
    )
    
    summary = response.choices[0].message.content
    print("总结完成！")
    return summary


def save_markdown(transcript, summary, title, save_path):
    """保存为单一Markdown文件"""
    # 清理文件名
    safe_title = sanitize_filename(title)
    filename = f"YOUTUBE_{safe_title}.md"
    filepath = os.path.join(save_path, filename)
    
    # 构建Markdown内容
    markdown_content = f"""# 原视频完整逐字稿

{transcript}

---

# 视频核心总结

{summary}
"""
    
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(markdown_content)
    
    print(f"\n✅ 文件已保存到: {filepath}")
    return filepath


def main():
    print("="*60)
    print("YouTube视频全自动处理流水线")
    print("="*60)
    
    # 0. 检查API Key
    if not GROQ_API_KEY or GROQ_API_KEY == "YOUR_GROQ_API_KEY_HERE":
        print("请在代码开头填写GROQ_API_KEY")
        return
    
    # 0. 检查命令行参数
    if len(sys.argv) < 2:
        print("用法: python3 youtube_pipeline.py <YouTube链接>")
        sys.exit(1)
    
    VIDEO_URL = sys.argv[1]
    
    # 1. 获取存储路径
    save_path = get_save_path()
    
    # 2. 获取视频标题
    video_title = get_video_title(VIDEO_URL)
    
    # 3. 下载音频
    audio_path = download_audio(VIDEO_URL)
    
    # 4. 转录音频
    transcript = transcribe_audio(audio_path)
    
    # 5. 生成总结
    summary = summarize_text(transcript)
    
    # 6. 保存Markdown文件
    save_markdown(transcript, summary, video_title, save_path)
    
    print("\n" + "="*60)
    print("处理完成！")
    print("="*60)


if __name__ == "__main__":
    main()
