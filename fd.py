import os
import re
import requests
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler, ContextTypes
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Получаем токен из переменных окружения
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    # Если нет в .env, вставьте токен здесь (НОВЫЙ, после отзыва старого!)
    TOKEN = "8295955927:AAF9DKtD86f7bFeNnNhlMjTXaI3uQpeH8S4"

DOWNLOAD_FOLDER = "downloads"

# Создаем папку для загрузок
if not os.path.exists(DOWNLOAD_FOLDER):
    os.makedirs(DOWNLOAD_FOLDER)

# Клавиатура главного меню
def main_menu_keyboard():
    keyboard = [
        [InlineKeyboardButton("📥 Скачать видео", callback_data='download')],
        [InlineKeyboardButton("ℹ️ Помощь", callback_data='help'),
         InlineKeyboardButton("📞 Поддержка", callback_data='support')]
    ]
    return InlineKeyboardMarkup(keyboard)

# Клавиатура после отправки ссылки
def after_link_keyboard():
    keyboard = [
        [InlineKeyboardButton("✅ Скачать видео", callback_data='process_download'),
         InlineKeyboardButton("🎵 Скачать аудио", callback_data='download_audio')],
        [InlineKeyboardButton("🔄 Отправить другую ссылку", callback_data='new_link'),
         InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
    ]
    return InlineKeyboardMarkup(keyboard)

# Клавиатура после скачивания
def after_download_keyboard():
    keyboard = [
        [InlineKeyboardButton("🔄 Скачать еще", callback_data='download'),
         InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
    ]
    return InlineKeyboardMarkup(keyboard)

# Функция для извлечения ID видео
def extract_video_id(url):
    patterns = [
        r'vm\.tiktok\.com/(\w+)',
        r'tiktok\.com/@[\w\.-]+/video/(\d+)',
        r'tiktok\.com/(?:@[\w\.-]+/)?video/(\d+)'
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1) if 'vm.tiktok' in url else match.group(1)
    return None

# Функция для получения информации о видео
def get_video_info(url):
    try:
        # Пробуем несколько API на случай, если один не работает
        apis = [
            f"https://tikwm.com/api/?url={url}",
            f"https://www.tikwm.com/api/?url={url}",
            f"https://api.tikmate.app/api/lookup?url={url}"
        ]
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json',
        }
        
        for api_url in apis:
            try:
                response = requests.get(api_url, headers=headers, timeout=10)
                logger.info(f"API {api_url} ответил с кодом {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    
                    # Проверяем разные форматы ответов
                    if data.get('code') == 0 and data.get('data'):
                        return data['data']
                    elif data.get('success') and data.get('data'):
                        return data['data']
                    elif data.get('url'):  # Для tikmate
                        return {
                            'play': data.get('url'),
                            'title': data.get('title', 'Видео TikTok'),
                            'author': {'nickname': data.get('author', 'Неизвестно')},
                            'duration': data.get('duration', 0),
                            'music': {'play': data.get('music'), 'title': data.get('music_title', 'Аудио')}
                        }
            except Exception as e:
                logger.warning(f"API {api_url} не сработал: {e}")
                continue
                
        return None
    except Exception as e:
        logger.error(f"Ошибка при получении информации: {e}")
        return None

# Функция для скачивания файла
def download_file(url, filename):
    try:
        if not url:
            return None
            
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://www.tiktok.com/'
        }
        
        response = requests.get(url, headers=headers, stream=True, timeout=60)
        
        if response.status_code == 200:
            filepath = os.path.join(DOWNLOAD_FOLDER, filename)
            
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            # Проверяем размер файла
            file_size = os.path.getsize(filepath)
            if file_size < 1024:  # Если файл меньше 1KB, вероятно, ошибка
                os.remove(filepath)
                return None
                
            return filepath
        return None
    except Exception as e:
        logger.error(f"Ошибка при скачивании файла: {e}")
        return None

# Создаем безопасный caption (ограничение Telegram: 1024 символа)
def create_safe_caption(title, author):
    # Ограничиваем длину
    safe_title = (title[:50] + '...') if len(title) > 50 else title
    safe_author = author[:30]
    
    caption = f"📹 {safe_title}\n👤 @{safe_author}\n\n✅ Скачано через TikTok Bot"
    
    # Проверяем, что не превышаем лимит Telegram
    if len(caption) > 1024:
        caption = caption[:1021] + "..."
    
    return caption

# Команда /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    welcome_text = f"""
👋 Привет, {user.first_name}!

Я бот для скачивания видео из TikTok!

📌 *Как использовать:*
1. Нажми кнопку "📥 Скачать видео"
2. Отправь ссылку на видео из TikTok
3. Выбери формат загрузки
4. Получи файл!

⚠️ *Важно:* Используйте только для личных целей.
    """
    
    # Проверяем, это команда или callback
    if update.message:
        await update.message.reply_text(
            welcome_text,
            reply_markup=main_menu_keyboard(),
            parse_mode='Markdown'
        )
    else:
        await update.callback_query.edit_message_text(
            welcome_text,
            reply_markup=main_menu_keyboard(),
            parse_mode='Markdown'
        )
    
    context.user_data.clear()

# Обработчик кнопок
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == 'main_menu':
        await start(update, context)
    
    elif data == 'download':
        await query.edit_message_text(
            "📥 *Скачать видео*\n\nПожалуйста, отправьте ссылку на видео из TikTok.\n\n"
            "Примеры ссылок:\n"
            "• https://vm.tiktok.com/ABC123/\n"
            "• https://www.tiktok.com/@user/video/123456789\n"
            "• https://tiktok.com/@user/video/123456789",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
            ]),
            parse_mode='Markdown'
        )
        context.user_data['awaiting_link'] = True
    
    elif data == 'help':
        help_text = """
❓ *Помощь*

📌 *Как скачать видео:*
1. Нажмите "📥 Скачать видео"
2. Отправьте ссылку на видео TikTok
3. Выберите формат (видео или аудио)
4. Дождитесь загрузки

🔗 *Какие ссылки поддерживаются:*
• https://vm.tiktok.com/...
• https://www.tiktok.com/@user/video/...
• https://tiktok.com/@user/video/...

⚠️ *Если возникли проблемы:*
• Проверьте ссылку
• Убедитесь, что видео доступно
• Попробуйте другую ссылку
• Обратитесь в поддержку
        """
        await query.edit_message_text(
            help_text,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
            ]),
            parse_mode='Markdown'
        )
    
    elif data == 'support':
        await query.edit_message_text(
            "📞 *Поддержка*\n\nЕсли у вас возникли проблемы:\n\n"
            "1. Проверьте правильность ссылки\n"
            "2. Убедитесь, что видео не удалено\n"
            "3. Попробуйте перезапустить бота (/start)\n\n"
            "Если проблема не решена, напишите разработчику.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
            ]),
            parse_mode='Markdown'
        )

# Обработчик текстовых сообщений
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    
    # Если пользователь отправил ссылку
    if context.user_data.get('awaiting_link') or any(x in text.lower() for x in ['tiktok.com', 'vm.tiktok']):
        
        if not ('tiktok.com' in text or 'vm.tiktok' in text):
            await update.message.reply_text(
                "❌ Это не похоже на ссылку TikTok. Пожалуйста, отправьте правильную ссылку.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Попробовать снова", callback_data='download'),
                     InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
                ])
            )
            return
        
        # Сохраняем ссылку
        context.user_data['last_link'] = text
        context.user_data['awaiting_link'] = False
        
        # Получаем информацию о видео
        status_msg = await update.message.reply_text("🔍 *Получаю информацию о видео...*", parse_mode='Markdown')
        
        try:
            video_info = get_video_info(text)
            
            if video_info:
                # Сохраняем информацию
                context.user_data['video_info'] = video_info
                
                # Формируем информацию о видео
                title = video_info.get('title', 'Без названия')
                author = video_info.get('author', {}).get('nickname', 'Неизвестно')
                duration = video_info.get('duration', 0)
                
                # Удаляем сообщение о статусе
                await status_msg.delete()
                
                info_text = f"""
✅ *Видео найдено!*

📝 *Название:* {title[:80]}
👤 *Автор:* @{author[:30]}
⏱ *Длительность:* {duration} сек

Выберите формат загрузки:
                """
                
                await update.message.reply_text(
                    info_text,
                    reply_markup=after_link_keyboard(),
                    parse_mode='Markdown'
                )
            else:
                await status_msg.edit_text(
                    "❌ *Не удалось получить информацию о видео.*\n\n"
                    "Возможные причины:\n"
                    "• Видео удалено или скрыто\n"
                    "• Ссылка неверная\n"
                    "• Проблемы с сервером",
                    parse_mode='Markdown',
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🔄 Попробовать другую ссылку", callback_data='download'),
                         InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
                    ])
                )
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            await status_msg.edit_text(
                f"❌ Ошибка: {str(e)[:100]}",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Попробовать снова", callback_data='download'),
                     InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
                ])
            )
    
    else:
        # Если отправлен не текст или не в режиме ожидания ссылки
        await update.message.reply_text(
            "🤔 *Что вы хотите сделать?*\n\n"
            "Нажмите кнопку '📥 Скачать видео', чтобы начать.",
            reply_markup=main_menu_keyboard(),
            parse_mode='Markdown'
        )

# Обработчик действий после получения ссылки
async def process_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == 'process_download':
        await download_video(update, context)
    
    elif data == 'download_audio':
        await download_audio(update, context)
    
    elif data == 'new_link':
        await query.edit_message_text(
            "🔄 *Отправьте новую ссылку на видео TikTok*",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
            ]),
            parse_mode='Markdown'
        )
        context.user_data['awaiting_link'] = True

# Функция скачивания видео
async def download_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    
    if 'video_info' not in context.user_data:
        await query.edit_message_text(
            "❌ Информация о видео не найдена. Отправьте ссылку заново.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Отправить ссылку", callback_data='download'),
                 InlineKeyboardButton("🏠 Главное меню", callback_data='main_menu')]
            ])
        )
        return
    
    video_info = context.user_data['video_info']
    video_url = video_info.get('play')
    
    if not video_url:
        await query.edit_message_text(
            "❌ Не удалось получить ссылку на видео.",
            reply_markup=after_download_keyboard()
        )
        return
    
    # Редактируем сообщение
    await query.edit_message_text("⏳ *Скачиваю видео... Это может занять несколько секунд.*", parse_mode='Markdown')
    
    try:
        # Скачиваем видео
        video_id = extract_video_id(context.user_data.get('last_link', '')) or "video"
        filename = f"tiktok_video_{video_id}.mp4"
        filepath = download_file(video_url, filename)
        
        if filepath and os.path.exists(filepath):
            try:
                # Получаем информацию для caption
                title = video_info.get('title', 'Видео TikTok')
                author = video_info.get('author', {}).get('nickname', 'Неизвестно')
                caption = create_safe_caption(title, author)
                
                # Проверяем размер файла
                file_size = os.path.getsize(filepath)
                max_size = 50 * 1024 * 1024  # 50MB - лимит Telegram
                
                if file_size > max_size:
                    await query.edit_message_text(
                        f"❌ Видео слишком большое ({file_size//1024//1024}MB). "
                        f"Лимит Telegram: 50MB.",
                        reply_markup=after_download_keyboard()
                    )
                    os.remove(filepath)
                    return
                
                with open(filepath, 'rb') as video_file:
                    await context.bot.send_video(
                        chat_id=query.message.chat_id,
                        video=video_file,
                        caption=caption,
                        parse_mode='Markdown',
                        supports_streaming=True,
                        read_timeout=60,
                        write_timeout=60,
                        connect_timeout=60
                    )
                
                # Отправляем сообщение с кнопками
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text="✅ *Видео успешно скачано!*",
                    reply_markup=after_download_keyboard(),
                    parse_mode='Markdown'
                )
                
                # Удаляем временный файл
                try:
                    os.remove(filepath)
                except:
                    pass
                
            except Exception as e:
                logger.error(f"Ошибка при отправке видео: {e}")
                await query.edit_message_text(
                    f"❌ Ошибка при отправке: {str(e)[:100]}",
                    reply_markup=after_download_keyboard()
                )
                # Пробуем удалить файл
                try:
                    if os.path.exists(filepath):
                        os.remove(filepath)
                except:
                    pass
        else:
            await query.edit_message_text(
                "❌ Не удалось скачать видео. Возможно, ссылка невалидна.",
                reply_markup=after_download_keyboard()
            )
    except Exception as e:
        logger.error(f"Общая ошибка при скачивании: {e}")
        await query.edit_message_text(
            "❌ Произошла ошибка. Попробуйте другую ссылку.",
            reply_markup=after_download_keyboard()
        )

# Функция скачивания аудио
async def download_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    
    if 'video_info' not in context.user_data:
        await query.edit_message_text(
            "❌ Информация о видео не найдена.",
            reply_markup=after_download_keyboard()
        )
        return
    
    video_info = context.user_data['video_info']
    music_info = video_info.get('music', {})
    
    # Пробуем получить ссылку на аудио
    music_url = music_info.get('play')
    if not music_url:
        # Если нет отдельной ссылки на аудио, используем видео
        music_url = video_info.get('play')
    
    if not music_url:
        await query.edit_message_text(
            "❌ Не удалось получить аудио дорожку.",
            reply_markup=after_download_keyboard()
        )
        return
    
    await query.edit_message_text("⏳ *Скачиваю аудио...*", parse_mode='Markdown')
    
    try:
        # Скачиваем аудио
        video_id = extract_video_id(context.user_data.get('last_link', '')) or "audio"
        filename = f"tiktok_audio_{video_id}.mp3"
        filepath = download_file(music_url, filename)
        
        if filepath and os.path.exists(filepath):
            try:
                # Получаем информацию об аудио
                music_title = music_info.get('title', 'Аудио TikTok')
                music_author = music_info.get('author', 'Неизвестно')
                
                # Безопасные значения
                safe_title = music_title[:30] if music_title else 'Аудио TikTok'
                safe_author = music_author[:20] if music_author else 'Неизвестно'
                
                caption = f"🎵 *{safe_title}*\n👤 {safe_author}\n\n✅ Скачано через TikTok Bot"
                
                with open(filepath, 'rb') as audio_file:
                    await context.bot.send_audio(
                        chat_id=query.message.chat_id,
                        audio=audio_file,
                        caption=caption,
                        parse_mode='Markdown',
                        title=safe_title[:64],
                        performer=safe_author[:64],
                        read_timeout=60,
                        write_timeout=60
                    )
                
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text="✅ *Аудио успешно скачано!*",
                    reply_markup=after_download_keyboard(),
                    parse_mode='Markdown'
                )
                
                try:
                    os.remove(filepath)
                except:
                    pass
                
            except Exception as e:
                logger.error(f"Ошибка при отправке аудио: {e}")
                await query.edit_message_text(
                    f"❌ Ошибка при отправке аудио: {str(e)[:100]}",
                    reply_markup=after_download_keyboard()
                )
                try:
                    if os.path.exists(filepath):
                        os.remove(filepath)
                except:
                    pass
        else:
            await query.edit_message_text(
                "❌ Не удалось скачать аудио.",
                reply_markup=after_download_keyboard()
            )
    except Exception as e:
        logger.error(f"Общая ошибка при скачивании аудио: {e}")
        await query.edit_message_text(
            "❌ Произошла ошибка при скачивании аудио.",
            reply_markup=after_download_keyboard()
        )

# Команда /help
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

# Обработчик ошибок
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Ошибка в боте: {context.error}", exc_info=True)
    
    if update and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "❌ Произошла ошибка. Попробуйте еще раз или отправьте другую ссылку.",
                reply_markup=main_menu_keyboard()
            )
        except:
            pass

# Основная функция
def main():
    # Проверяем токен
    if TOKEN == "ВАШ_НОВЫЙ_ТОКЕН_ЗДЕСЬ":
        print("❌ ОШИБКА: Вы не установили токен бота!")
        print("\nПожалуйста, выполните следующие шаги:")
        print("1. Отзовите старый токен в @BotFather")
        print("2. Получите новый токен")
        print("3. Создайте файл .env с содержимым:")
        print("   TELEGRAM_BOT_TOKEN=ваш_новый_токен")
        print("\nИли вставьте токен прямо в код (строка 25)")
        return
    
    print("🤖 Запуск TikTok Downloader Bot...")
    print(f"📂 Папка загрузок: {os.path.abspath(DOWNLOAD_FOLDER)}")
    print("⚙️  Бот настроен и готов к работе!")
    print("🔄 Используются несколько API для надежности")
    print("📏 Автоматическая обрезка длинных подписей")
    print("⏱  Увеличенные таймауты для больших файлов")
    
    try:
        # Создаем приложение
        application = Application.builder().token(TOKEN).build()
        
        # Добавляем обработчики команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("help", help_command))
        
        # Добавляем обработчики кнопок
        application.add_handler(CallbackQueryHandler(button_handler, pattern='^(download|help|support|main_menu)$'))
        application.add_handler(CallbackQueryHandler(process_action, pattern='^(process_download|download_audio|new_link)$'))
        
        # Добавляем обработчик текстовых сообщений
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
        
        # Добавляем обработчик ошибок
        application.add_error_handler(error_handler)
        
        # Запускаем бота
        print("\n✅ Бот запущен успешно!")
        print("📱 Откройте Telegram и найдите своего бота")
        print("🔗 Отправьте ссылку на видео TikTok")
        print("⏸️  Нажмите Ctrl+C для остановки")
        
        application.run_polling()
        
    except Exception as e:
        print(f"\n❌ Критическая ошибка при запуске: {e}")
        print("Проверьте ваш токен и подключение к интернету.")

if __name__ == "__main__":
    main()