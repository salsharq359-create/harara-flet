"""Interface language: Arabic (right to left) or English.

The code is written with English text; t() returns the Arabic version when the
language is Arabic. Text with values uses {names}: t("Battery at {pct}%", pct=80).
A text with no Arabic entry stays in English, so a missing line never breaks a screen.
"""
from .rules import LEVEL_LABEL

_lang = "en"


def set_lang(code: str) -> None:
    global _lang
    _lang = "ar" if code == "ar" else "en"


def lang() -> str:
    return _lang


def is_rtl() -> bool:
    return _lang == "ar"


def t(text: str, **values) -> str:
    out = AR.get(text, text) if _lang == "ar" else text
    if values and _lang == "ar":
        # a temperature such as "40°C" or "-0.1°" inside an Arabic sentence would show as "C°40"
        values = {k: ltr(v) if isinstance(v, str) and "°" in v and not v.startswith("\u200e") else v
                  for k, v in values.items()}
    return out.format(**values) if values else out


def ltr(text: str) -> str:
    """Keep a signed number such as "+2°" or "-12%/h" in its order inside Arabic text."""
    return "\u200e" + text + "\u200e" if _lang == "ar" else text   # both sides: "°" stays at the end


def level_label(level: str) -> str:
    return t(LEVEL_LABEL[level])


AR = {
    # levels and short words
    "Normal": "طبيعي", "Warm": "دافئ", "Hot": "حار", "Critical": "حرج", "Unknown": "غير معروف",
    "Harara": "حرارة", "Home": "الرئيسية", "Log": "السجل", "Apps": "التطبيقات", "Settings": "الإعدادات",
    "Battery": "البطارية", "Charger": "الشاحن", "Plugged": "متصل", "Tip": "نصيحة", "Open": "فتح",
    "View": "عرض", "Now": "الآن", "Today": "اليوم", "Week": "الأسبوع", "Peak": "الأعلى",
    "Average": "المتوسط", "Alerts": "التنبيهات", "Unit": "وحدة القياس", "Export": "تصدير",
    "Allow": "السماح", "Not now": "ليس الآن", "Dismiss": "تجاهل", "See fixes": "عرض الحلول",
    "Language": "اللغة", "laptop": "اللابتوب", "phone": "الجوال",
    "Mon": "الإثنين", "Tue": "الثلاثاء", "Wed": "الأربعاء", "Thu": "الخميس", "Fri": "الجمعة",
    "Sat": "السبت", "Sun": "الأحد",
    "{n} min": "{n} د", "am": "ص", "pm": "م", "{h} am": "{h} صباحاً", "{h} pm": "{h} مساءً",

    # welcome
    "Watch your phone… before it overheats": "راقب جوالك… قبل ما يسخن",
    "Live heat-level monitoring": "مراقبة مستوى الحرارة لحظياً",
    "Live temperature monitoring": "مراقبة الحرارة لحظياً",
    "Alert on screen when it gets Hot": "تنبيه على الشاشة لما يصير حار",
    "Alert when it passes your safe limit": "تنبيه عند تجاوز الحد الآمن",
    "One-tap practical fixes": "حلول عملية بضغطة",
    "Honest: it measures heat, it does not fake “cooling”": "صادق: يقيس الحرارة، وما يدّعي «التبريد»",
    "Start monitoring": "ابدأ المراقبة",
    "Allow notifications when asked, so Harara can warn you.": "اسمح بالإشعارات لما تنطلب، عشان حرارة ينبهك.",

    # home
    "Heat level": "مستوى الحرارة", "Battery temp": "حرارة البطارية", "Laptop temp": "حرارة اللابتوب",
    "Not shared": "غير متاحة", "Hottest (1h)": "الأعلى (ساعة)", "Last hour": "آخر ساعة",
    "See suggested actions": "عرض الإجراءات المقترحة",
    "All good. Harara checks every 30 seconds while it is open.": "كل شي تمام. حرارة يفحص كل 30 ثانية وهو مفتوح.",
    "Heating fast: +{rise}° in 10 min. {action} before it reaches {limit}.":
        "يسخن بسرعة: +{rise}° خلال 10 دقائق. {action} قبل ما يوصل {limit}.",
    "Safe charging is on: Harara reminds you to unplug at {pct}%.":
        "الشحن الآمن مفعّل: حرارة يذكرك تفصل الشاحن عند {pct}%.",
    "This laptop does not share its temperature with apps, so Harara shows battery and charger only. Running Harara as administrator may help.":
        "هذا اللابتوب ما يشارك حرارته مع البرامج، فحرارة يعرض البطارية والشاحن فقط. تشغيل حرارة كمسؤول (Administrator) ممكن يساعد.",

    # alert
    "Alerts at: Hot or Critical": "ينبه عند: حار أو حرج", "Safe limit: {limit}": "الحد الآمن: {limit}",
    "Harara · now": "حرارة · الآن", "Your phone is hot": "جوالك حار",
    "Tip: keep the phone out of direct sunlight": "نصيحة: أبعد الجوال عن أشعة الشمس المباشرة",
    "Your phone is hot: {temp}": "جوالك حار: {temp}", "Your laptop is hot: {temp}": "اللابتوب حار: {temp}",
    "Above the safe limit ({limit}). Open Harara for suggested actions.":
        "فوق الحد الآمن ({limit}). افتح حرارة لعرض الإجراءات المقترحة.",
    "Heat level {level} (hot from {hot}°C). Close heavy programs and keep the vents clear.":
        "مستوى الحرارة {level} (حار من {hot}°م). سكّر البرامج الثقيلة وخلّ فتحات التهوية مفتوحة.",
    "Heat level: {level}": "مستوى الحرارة: {level}",
    "Your iPhone is running hot. Open Harara for suggested actions.": "الأيفون حار. افتح حرارة لعرض الإجراءات المقترحة.",

    # suggested actions
    "Suggested Actions": "الإجراءات المقترحة", "Heavy apps ({n})": "التطبيقات الثقيلة ({n})",
    "Unplug the charger": "افصل الشاحن", "Charging while hot is the biggest heat source.": "الشحن والجوال حار أكبر مصدر للحرارة.",
    "Lower brightness to 40%": "خفّض السطوع إلى 40%", "Brightness lowered to 40%": "تم خفض السطوع إلى 40%",
    "The screen is one of the main heat sources.": "الشاشة من أكبر مصادر الحرارة.",
    "Power saving mode": "وضع توفير الطاقة", "Limits background work and CPU speed.": "يقلل العمل في الخلفية وسرعة المعالج.",
    "See which apps you used most in the last hour.": "شوف التطبيقات اللي استخدمتها أكثر في آخر ساعة.",
    "Pause games for now": "أوقف الألعاب مؤقتاً", "Games and long video recording heat the phone fast.": "الألعاب وتصوير الفيديو الطويل يسخنون الجوال بسرعة.",
    "Keep the phone out of direct sunlight": "أبعد الجوال عن أشعة الشمس", "Especially inside a parked car.": "خصوصاً داخل السيارة الواقفة.",
    "Lower your brightness": "خفّض السطوع", "Swipe down for Control Center and dim the screen.": "اسحب من فوق لمركز التحكم وخفّض إضاءة الشاشة.",
    "Press the brightness key (F5 on many laptops) or use Quick Settings.": "اضغط زر السطوع (F5 في أغلب اللابتوبات) أو استخدم الإعدادات السريعة.",
    "Close heavy programs": "سكّر البرامج الثقيلة",
    "Games, video editing and many browser tabs make the laptop work hardest.": "الألعاب ومونتاج الفيديو وكثرة تبويبات المتصفح تتعب اللابتوب أكثر شي.",
    "Keep the vents clear": "خلّ فتحات التهوية مفتوحة", "Use the laptop on a desk, not on a bed, blanket or your lap.": "استخدم اللابتوب على مكتب، مو على السرير أو البطانية أو حضنك.",
    "Unplug the charger for a while": "افصل الشاحن شوي", "Charging while hot adds heat.": "الشحن وهو حار يزيد الحرارة.",
    "Started at {start}, now {now}": "بدأ عند {start}، والحين {now}",
    "Apply the actions and watch the temperature drop here.": "طبّق الإجراءات وتابع نزول الحرارة هنا.",
    "Apply the actions and watch the heat level here.": "طبّق الإجراءات وتابع مستوى الحرارة هنا.",
    "This laptop does not share its temperature, so Harara cannot show the change here.": "هذا اللابتوب ما يشارك حرارته، فحرارة ما يقدر يعرض التغيير هنا.",

    # log
    "Heat Log": "سجل الحرارة", "Temperature Log": "سجل الحرارة", "Hottest level": "أعلى مستوى",
    "Time hot": "وقت السخونة", "No data yet": "ما فيه بيانات للحين", "Hottest moment": "أعلى وقت سخونة",
    "while charging": "أثناء الشحن", "on battery": "على البطارية",
    "Tips for you": "نصائح لك", "From your own readings in the last 7 days.": "من قراءاتك أنت في آخر 7 أيام.",
    "Tips are on the way": "النصائح جاية",
    "Harara needs a few days of readings to learn your habits ({count} of {need} so far).":
        "حرارة يحتاج قراءات كم يوم عشان يتعلم عاداتك ({count} من {need} للحين).",
    "Most heat comes while charging": "أغلب السخونة وقت الشحن",
    "{pct}% of your warm moments were on the charger. Charge out of the sun, without a case, and avoid gaming while charging.":
        "{pct}% من أوقات السخونة كانت على الشاحن. اشحن بعيد عن الشمس وبدون كفر، وتجنب اللعب وقت الشحن.",
    "Your hot hour: around {hour}": "ساعة السخونة عندك: حوالي {hour}",
    "Your {device} is most often warm at this time. Plan heavy use and charging for cooler hours.":
        "{device} يسخن أكثر في هذا الوقت. خلّ الاستخدام الثقيل والشحن لأوقات أبرد.",
    "Long time at 100%": "وقت طويل على 100%",
    "{pct}% of your charging time was at 100%. Unplug sooner; safe charging mode reminds you at 80%.":
        "{pct}% من وقت الشحن كان على 100%. افصل الشاحن أبكر، ووضع الشحن الآمن يذكرك عند 80%.",
    "You charge at night": "تشحن بالليل",
    "Most of your charging happens after midnight. Turn on Optimized Charging so the battery waits at 80%.":
        "أغلب شحنك بعد نص الليل. فعّل «الشحن المحسّن» عشان البطارية توقف عند 80% لين تحتاجها.",
    "{app} heats your {device} most": "{app} يسخّن {device} أكثر شي",
    "Up to +{rise}° in one session. Take breaks and lower the brightness while using it.":
        "لين +{rise}° في جلسة وحدة. خذ استراحات وخفّض السطوع وأنت تستخدمه.",
    "{app} drains the battery fastest": "{app} يستهلك البطارية أسرع شي",
    "About {rate}% per hour. Lower the brightness and close it fully when you finish.":
        "حوالي {rate}% بالساعة. خفّض السطوع وسكّره تماماً لما تخلص.",
    "Healthy habits": "عاداتك صحية", "No heat pattern stands out this week. Keep it up.": "ما فيه نمط سخونة واضح هالأسبوع. استمر.",

    # apps and sessions
    "Power-Hungry Apps": "التطبيقات المستهلكة", "Track an app": "تتبع تطبيق",
    "Start, use the app, then stop. Harara records heat and battery during it.":
        "ابدأ، استخدم التطبيق، وبعدين أوقف. حرارة يسجل الحرارة والبطارية خلالها.",
    "App name, e.g. Game or Video": "اسم التطبيق، مثل لعبة أو فيديو",
    "Start session": "ابدأ الجلسة", "Stop session": "أوقف الجلسة", "Not running.": "ما فيه جلسة شغالة.",
    "Running: {app} since {time}": "شغالة: {app} من {time}",
    "Screen time in the last hour": "وقت الشاشة في آخر ساعة",
    "Allow “Usage access” for Harara to see which apps you used most.": "فعّل «الوصول إلى الاستخدام» لحرارة عشان يعرف التطبيقات اللي استخدمتها أكثر.",
    "iPhone does not let apps see how other apps use power. Open Settings › Battery to see the list.":
        "الأيفون ما يسمح للتطبيقات تشوف استهلاك التطبيقات الثانية. افتح الإعدادات › البطارية عشان تشوف القائمة.",
    "Windows does not tell apps how other programs use power. Open Task Manager › Processes to see which programs work hardest.":
        "ويندوز ما يعطي البرامج استهلاك البرامج الثانية. افتح مدير المهام › العمليات عشان تشوف أثقل البرامج.",
    "Open iPhone Settings": "افتح إعدادات الأيفون", "Open Task Manager": "افتح مدير المهام",
    "Manage apps in Settings": "إدارة التطبيقات من الإعدادات",
    "Session saved.": "انحفظت الجلسة.", "Type the app name first, then start.": "اكتب اسم التطبيق أول، وبعدين ابدأ.",
    "Allow tracking first.": "اسمح بالتتبع أول.",
    "Started: {app}. Keep Harara open while you use it.": "بدأت: {app}. خلّ حرارة مفتوح وأنت تستخدمه.",
    "heat {rise}°": "الحرارة {rise}°", "peak {peak}°": "الأعلى {peak}°", "battery -{rate}%/h": "البطارية -{rate}%/ساعة",
    "iPhone: heat as level only": "الأيفون: الحرارة كمستوى فقط", "charged during session": "انشحن خلال الجلسة",
    "Allow Harara to track app sessions?": "تسمح لحرارة يتتبع جلسات التطبيقات؟",
    "Harara will read which apps were on screen in the last hour (Android “Usage access”) and record heat and battery during sessions you start. Everything stays on this phone.":
        "حرارة بيقرأ التطبيقات اللي كانت على الشاشة في آخر ساعة («الوصول إلى الاستخدام» في أندرويد)، ويسجل الحرارة والبطارية في الجلسات اللي تبدأها. كل شي يبقى في جوالك.",
    "Harara will record the heat level and battery while you track an app you name. iPhone does not let Harara see other apps, so you start and stop each session yourself. Everything stays on this phone.":
        "حرارة بيسجل مستوى الحرارة والبطارية وأنت تتبع تطبيق تكتب اسمه. الأيفون ما يسمح لحرارة يشوف التطبيقات الثانية، فأنت تبدأ وتوقف كل جلسة بنفسك. كل شي يبقى في جوالك.",
    "Harara will record the laptop's heat and battery while you track a program you name. Windows does not let Harara see other programs, so you start and stop each session yourself. Everything stays on this laptop.":
        "حرارة بيسجل حرارة اللابتوب وبطاريته وأنت تتبع برنامج تكتب اسمه. ويندوز ما يسمح لحرارة يشوف البرامج الثانية، فأنت تبدأ وتوقف كل جلسة بنفسك. كل شي يبقى في اللابتوب.",
    "Tracking is off. You can turn it on in Settings.": "التتبع مطفي. تقدر تشغله من الإعدادات.",
    "Tracking allowed.": "تم السماح بالتتبع.",

    # settings
    "Alert limit": "حد التنبيه", "Dark mode": "الوضع الليلي",
    "Auto-lower brightness when hot": "خفض السطوع تلقائياً لما يسخن", "Alert while charging": "التنبيه أثناء الشحن",
    "Safe charging mode": "وضع الشحن الآمن",
    "Reminds you to unplug at 80% and warns early when the device is warm on the charger.":
        "يذكرك تفصل الشاحن عند 80%، وينبهك بدري إذا سخن الجهاز وهو على الشحن.",
    "Weekly report": "تقرير أسبوعي", "Track app sessions": "تتبع جلسات التطبيقات",
    "Encrypted backup (AES-256)": "نسخة احتياطية مشفرة (AES-256)", "Passphrase (8+ characters)": "كلمة السر (8 أحرف أو أكثر)",
    "Readings are compressed, checked with CRC-32 and encrypted with your passphrase.": "القراءات تنضغط، وتنفحص بـ CRC-32، وتتشفر بكلمة السر حقتك.",
    "Use a passphrase of at least 8 characters.": "استخدم كلمة سر من 8 أحرف على الأقل.",
    "Encrypted backup is not available in this build.": "النسخة الاحتياطية المشفرة غير متاحة في هذي النسخة.",
    "Saved {n} readings in {kb} KB: {file}": "انحفظت {n} قراءة في {kb} كيلوبايت: {file}",
    "On a laptop Harara reads the temperature Windows shares (when it does) and alerts from {hot}°C, because laptops run hotter than phone batteries. Harara checks while it is open.":
        "في اللابتوب، حرارة يقرأ الحرارة اللي يشاركها ويندوز (إذا شاركها)، وينبه من {hot}°م لأن اللابتوب أسخن من بطارية الجوال. حرارة يفحص وهو مفتوح.",
    "On iPhone, Apple only shares a heat level (Normal, Warm, Hot, Critical), not a temperature, so there is no °C limit to set: Harara alerts at Hot or Critical. iPhone also pauses Harara when you leave it, so checks and alerts happen while the app is open.":
        "في الأيفون، أبل تعطي مستوى الحرارة فقط (طبيعي، دافئ، حار، حرج) بدون رقم، فما فيه حد بالدرجات: حرارة ينبه عند حار أو حرج. والأيفون يوقف حرارة لما تطلع منه، فالفحص والتنبيه يصيرون والتطبيق مفتوح.",
    "Harara checks and alerts while the app is open. When you leave the app, the phone may pause it, so keep Harara open while you game or charge. On iPhone, Apple only shares a heat level (Normal, Warm, Hot, Critical), so alerts use that level instead of a number.":
        "حرارة يفحص وينبه والتطبيق مفتوح. لما تطلع من التطبيق ممكن الجوال يوقفه، فخلّه مفتوح وأنت تلعب أو تشحن. في الأيفون، أبل تعطي مستوى الحرارة فقط، فالتنبيه يعتمد على المستوى بدل الرقم.",
    "Open Harara automatically": "افتح حرارة تلقائياً",
    "iPhone pauses Harara when you leave it. A Shortcuts automation can open it for you when you plug in the charger, when the phone often gets hot.":
        "الأيفون يوقف حرارة لما تطلع منه. أتمتة من تطبيق الاختصارات تقدر تفتحه لك لما توصل الشاحن، لأن الجوال يسخن غالباً وقتها.",
    "Open the Shortcuts app › Automation › +.": "افتح تطبيق الاختصارات › الأتمتة › +.",
    "Choose Charger › Is Connected (or Battery Level › Falls Below 20%).": "اختر الشاحن › متصل (أو مستوى البطارية › أقل من 20%).",
    "Choose Run Immediately, then add the action Open App › Harara.": "اختر «تشغيل فوراً»، وأضف إجراء فتح التطبيق › حرارة.",

    # privacy and about (TM260)
    "Privacy and your data": "الخصوصية وبياناتك", "About and licences": "عن حرارة والتراخيص",
    "Readings": "القراءات", "App sessions": "جلسات التطبيقات", "On": "مفعّل", "Off": "مطفي",
    "Time, temperature or heat level, battery and charger. Kept 30 days.": "الوقت، والحرارة أو مستواها، والبطارية، والشاحن. تنحفظ 30 يوم.",
    "Alerts Harara sent. Kept 30 days.": "التنبيهات اللي أرسلها حرارة. تنحفظ 30 يوم.",
    "Names you typed and their heat and battery. Kept 30 days.": "أسماء التطبيقات اللي كتبتها مع حرارتها وبطاريتها. تنحفظ 30 يوم.",
    "Everything stays on this device. Harara has no account and no server, and sends your readings nowhere.":
        "كل شي يبقى في جهازك. حرارة ما عنده حساب ولا سيرفر، وما يرسل قراءاتك لأي مكان.",
    "Never stored": "ما ينحفظ أبداً",
    "Your name, phone number, location, contacts, photos or advertising ID.": "اسمك، رقمك، موقعك، جهات الاتصال، الصور، أو معرّف الإعلانات.",
    "App-session tracking: {state}": "تتبع جلسات التطبيقات: {state}", "Oldest reading: {date}": "أقدم قراءة: {date}",
    "Delete all my data": "احذف كل بياناتي",
    "Deletes readings, alerts and sessions now. Your settings stay.": "يحذف القراءات والتنبيهات والجلسات الحين. وإعداداتك تبقى.",
    "Delete all your data?": "تحذف كل بياناتك؟",
    "This erases every reading, alert and session on this device. It cannot be undone.":
        "بينمسح كل قراءة وتنبيه وجلسة في هذا الجهاز، وما تقدر ترجعها.",
    "Cancel": "إلغاء", "Delete": "حذف", "All your data was deleted.": "انحذفت كل بياناتك.",
    "Version {v}": "الإصدار {v}", "Our promise": "وعدنا",
    "Harara shows only what your device really measures. It never claims to cool your device, and it says so when a reading is not available.":
        "حرارة يعرض بس اللي يقيسه جهازك فعلاً. ما يدّعي إنه يبرّد جهازك، ويقول لك بصراحة إذا القراءة مو متاحة.",
    "Not a safety device": "مو جهاز سلامة",
    "Harara helps you notice heat. It is not a safety device and comes with no warranty. If your device is very hot, swollen or smells of burning, stop using it and contact the maker.":
        "حرارة يساعدك تنتبه للسخونة. هو مو جهاز سلامة وما عليه ضمان. إذا جهازك حار جداً أو منتفخ أو تطلع منه ريحة حريق، وقف استخدامه وتواصل مع الشركة المصنّعة.",
    "Open-source licences": "تراخيص المصادر المفتوحة",
    "Harara is built with these open-source parts. Thank you to their authors.": "حرارة مبني بهذي الأجزاء مفتوحة المصدر. شكراً لأصحابها.",
    "Student project, Arab Open University.": "مشروع طالبة، الجامعة العربية المفتوحة.",

    # notifications
    "Your weekly heat report": "تقرير الحرارة الأسبوعي",
    "Open Harara to see how hot your phone got this week.": "افتح حرارة وشوف كم سخن جوالك هالأسبوع.",
    "Warm while charging": "دافئ أثناء الشحن",
    "Your device is getting warm on the charger. Unplug it for a while to protect the battery.":
        "جهازك يسخن وهو على الشاحن. افصله شوي عشان تحمي البطارية.",
    "Battery at {pct}%": "البطارية {pct}%",
    "Unplug now to protect the battery. Charging to 100% often wears it faster.":
        "افصل الشاحن الحين عشان تحمي البطارية. الشحن لـ 100% دايماً يستهلكها أسرع.",
}

# ---------- 0.6: forecast, causes, weekly report, battery saver, processor ----------
AR.update({
    "Forecast in 10 minutes": "التوقع بعد 10 دقائق",
    "Forecast early warning": "تنبيه مبكر من التوقع",
    "Warns you when the forecast says the device will pass the limit within 10 minutes.":
        "ينبهك إذا توقّع حرارة أن الجهاز سيتجاوز الحد خلال 10 دقائق.",
    "Harara needs a few minutes of readings to forecast.": "حرارة يحتاج بضع دقائق من القراءات حتى يتوقع.",
    "iPhone shares only a heat level, not a number, so Harara cannot forecast it.":
        "الآيفون يعطي مستوى الحرارة فقط وليس رقماً، لذلك لا يستطيع حرارة توقعها.",
    "This laptop does not share its temperature, so there is no forecast.":
        "هذا اللابتوب لا يشارك حرارته، لذلك لا يوجد توقع.",
    "Rising {rate} a minute: it may reach {limit} in about {m} min.":
        "ترتفع {rate} كل دقيقة: قد تصل إلى {limit} خلال {m} دقيقة تقريباً.",
    "Rising: about {temp} in 10 minutes.": "في ارتفاع: حوالي {temp} بعد 10 دقائق.",
    "Cooling down: about {temp} in 10 minutes.": "تبرد: حوالي {temp} بعد 10 دقائق.",
    "Steady: about {temp} in 10 minutes.": "ثابتة: حوالي {temp} بعد 10 دقائق.",
    "Heat forecast: getting hot": "توقع الحرارة: الجهاز سيسخن",
    "At this pace your {device} may reach {limit} in about {m} min.":
        "بهذه السرعة قد يصل {device} إلى {limit} خلال {m} دقيقة تقريباً.",
    "Likely cause: {causes}.": "السبب المحتمل: {causes}.",
    "charging": "الشحن",
    "charging near full ({pct}%)": "الشحن وهو شبه ممتلئ ({pct}%)",
    "{app} using {cpu}% of the processor": "{app} يستخدم {cpu}% من المعالج",
    "a busy processor ({cpu}%)": "معالج مشغول ({cpu}%)",
    "using {app}": "استخدام {app}",
    "{app} ({min} min on screen)": "{app} ({min} دقيقة على الشاشة)",
    "heavy use (games, camera or video)": "استخدام ثقيل (ألعاب أو كاميرا أو فيديو)",
    "heavy use or hot surroundings": "استخدام ثقيل أو مكان حار",
    "hot surroundings (sun or a hot car)": "مكان حار (الشمس أو سيارة حارة)",
    "Battery saver mode": "وضع توفير الشحن",
    "Opens Settings › Battery. Turn on Low Power Mode there.":
        "يفتح الإعدادات › البطارية. شغّلي وضع الطاقة المنخفضة من هناك.",
    "Opens Settings › Battery. Turn on Power saving there.":
        "يفتح الإعدادات › البطارية. شغّلي توفير الطاقة من هناك.",
    "Opens Settings › Power & battery. Turn on Battery saver there.":
        "يفتح الإعدادات › الطاقة والبطارية. شغّلي موفّر البطارية من هناك.",
    "The Battery page opens on a phone or a Windows laptop.": "صفحة البطارية تفتح على الجوال أو لابتوب ويندوز.",
    "Processor": "المعالج",
    "Programs using the processor now (over one second).": "البرامج التي تستخدم المعالج الآن (خلال ثانية واحدة).",
    "Reading the busiest programs…": "جاري قراءة أكثر البرامج استخداماً…",
    "Refresh": "تحديث",
    "Windows did not list the programs. Open Task Manager › Processes to see which programs work hardest.":
        "ويندوز لم يعرض البرامج. افتحي إدارة المهام › العمليات لتري أكثر البرامج عملاً.",
    "Weekly report": "التقرير الأسبوعي",
    "This week against last week, and export your readings.": "هذا الأسبوع مقارنة بالأسبوع الماضي، وتصدير قراءاتك.",
    "Cooler than last week": "أبرد من الأسبوع الماضي",
    "Hotter than last week": "أسخن من الأسبوع الماضي",
    "About the same as last week": "تقريباً مثل الأسبوع الماضي",
    "Your first week with Harara": "أسبوعك الأول مع حرارة",
    "No readings this week yet": "لا توجد قراءات هذا الأسبوع بعد",
    "Average {avg} ({change} against last week).": "المتوسط {avg} ({change} مقارنة بالأسبوع الماضي).",
    "{n} readings · {alerts} alerts (last week {prev}).": "{n} قراءة · {alerts} تنبيه (الأسبوع الماضي {prev}).",
    "Hottest moment each day": "أعلى حرارة في كل يوم",
    "Hottest level each day": "أعلى مستوى حرارة في كل يوم",
    "Time warm or hotter": "وقت الدفء أو أكثر",
    "Of that on the charger": "منه على الشاحن",
    "Export your readings": "تصدير قراءاتك",
    "Every reading from the last 30 days as a CSV file, for Excel or Google Sheets.":
        "كل القراءات في آخر 30 يوماً كملف CSV يفتح في Excel أو Google Sheets.",
    "Export CSV": "تصدير CSV",
    "No readings to export yet.": "لا توجد قراءات للتصدير بعد.",
    "Harara readings": "قراءات حرارة",
    "Exported {n} readings.": "تم تصدير {n} قراءة.",
    "Saved {n} readings to {path}": "تم حفظ {n} قراءة في {path}",
    "Export did not work on this device.": "التصدير لم يعمل على هذا الجهاز.",
})

# ---------- 0.7: danger level, its reasons and what to do ----------
AR.update({
    "Safe": "آمن", "Caution": "انتباه", "Elevated": "مرتفع", "Danger": "خطر", "Severe danger": "خطر شديد",
    "Danger level": "درجة الخطورة",
    "Why this colour?": "لماذا هذا اللون؟",
    "What to do?": "ماذا نعمل؟",
    "What to do now": "ماذا نعمل الآن",
    "More actions": "إجراءات أخرى",
    "Danger level: {level}": "درجة الخطورة: {level}",
    "Colours: green safe, yellow caution, orange elevated, red danger, purple severe danger.":
        "الألوان: الأخضر آمن، الأصفر انتباه، البرتقالي مرتفع، الأحمر خطر، البنفسجي خطر شديد.",
    "No risk. Use your device normally.": "لا يوجد خطر. استخدمي جهازك بشكل طبيعي.",
    "Getting warm. Nothing to worry about yet, but watch it.": "بدأ يسخن. لا داعي للقلق بعد، لكن راقبيه.",
    "Rising risk. Act now so it does not get worse.": "الخطر يزيد. تصرفي الآن حتى لا يسوء.",
    "High risk of overheating, which wears the battery. Act right away.": "خطر عالٍ من السخونة الزائدة، وهذا يضر البطارية. تصرفي فوراً.",
    "Dangerous heat. Stop using the device now.": "حرارة خطيرة. توقفي عن استخدام الجهاز الآن.",
    "This device does not share its temperature.": "هذا الجهاز لا يشارك حرارته.",
    # reasons
    "Battery temperature": "حرارة البطارية", "Laptop temperature": "حرارة اللابتوب",
    "{what} {temp} is below the Warm band.": "{what} {temp} أقل من مستوى الدفء.",
    "{what} {temp} is in the {band} band (from {start}).": "{what} {temp} في مستوى {band} (يبدأ من {start}).",
    "The system reports the heat level {level}.": "النظام يبلغ عن مستوى حرارة {level}.",
    "The system reports the heat level {level}, even at {temp}.": "النظام يبلغ عن مستوى حرارة {level}، مع أن الحرارة {temp}.",
    "This laptop does not share its temperature with apps.": "هذا اللابتوب لا يشارك حرارته مع التطبيقات.",
    "Charging while warm adds heat.": "الشحن والجهاز دافئ يزيد الحرارة.",
    "Charging while warm with the battery nearly full ({pct}%).": "الشحن والجهاز دافئ والبطارية شبه ممتلئة ({pct}%).",
    "Rising fast: up {rise} in the last 10 minutes.": "ترتفع بسرعة: زادت {rise} في آخر 10 دقائق.",
    "The forecast passes the limit in about {m} min.": "التوقع يتجاوز الحد خلال {m} دقيقة تقريباً.",
    "{app} is using {cpu}% of the processor.": "{app} يستخدم {cpu}% من المعالج.",
    "The processor is busy ({cpu}%).": "المعالج مشغول ({cpu}%).",
    "You are using {app}.": "أنتِ تستخدمين {app}.",
    "{app} was on screen {min} min of the last 10.": "{app} كان على الشاشة {min} دقيقة من آخر 10.",
    "Heavy use (games, camera or video).": "استخدام ثقيل (ألعاب أو كاميرا أو فيديو).",
    "Heavy use or hot surroundings.": "استخدام ثقيل أو مكان حار.",
    "Hot surroundings (sun or a hot car).": "مكان حار (الشمس أو سيارة حارة).",
    # steps
    "Stop using the phone now": "توقفي عن استخدام الجوال الآن",
    "Close the game, camera or video. If it stays this hot, turn the phone off for 15 minutes.":
        "أغلقي اللعبة أو الكاميرا أو الفيديو. إذا بقي بهذه الحرارة، أطفئي الجوال 15 دقيقة.",
    "Save your work and stop": "احفظي عملك وتوقفي",
    "Close heavy programs now. If it stays this hot, shut the laptop down for 15 minutes.":
        "أغلقي البرامج الثقيلة الآن. إذا بقي بهذه الحرارة، أطفئي اللابتوب 15 دقيقة.",
    "Unplug the charger": "افصلي الشاحن",
    "Charging while hot is the biggest heat source.": "الشحن والجهاز حار هو أكبر مصدر للحرارة.",
    "Unplug the charger: the battery is at {pct}%": "افصلي الشاحن: البطارية {pct}%",
    "Charging a nearly full battery while it is hot wears it fastest.": "شحن بطارية شبه ممتلئة وهي حارة يستهلكها أسرع شيء.",
    "Close {app}": "أغلقي {app}",
    "It is the program working the processor hardest. Task Manager can end it.":
        "هو البرنامج الذي يشغّل المعالج أكثر. تستطيع إدارة المهام إنهاءه.",
    "It is the app heating the device the most right now.": "هو التطبيق الذي يسخّن الجهاز أكثر الآن.",
    "Close heavy programs": "أغلقي البرامج الثقيلة",
    "Games, video editing and many browser tabs work the processor hardest.":
        "الألعاب وتحرير الفيديو وكثرة تبويبات المتصفح تشغّل المعالج أكثر.",
    "Pause games, camera and video": "أوقفي الألعاب والكاميرا والفيديو",
    "These work the processor and screen hardest.": "هذه تشغّل المعالج والشاشة أكثر.",
    "Take a 10-minute break": "خذي استراحة 10 دقائق",
    "The heat is climbing fast. A short pause stops it before it gets worse.":
        "الحرارة ترتفع بسرعة. استراحة قصيرة توقفها قبل أن تزيد.",
    "Act now: the limit is about {m} min away": "تصرفي الآن: الحد بعد {m} دقيقة تقريباً",
    "Unplugging and closing heavy apps now keeps it from getting hot.":
        "فصل الشاحن وإغلاق التطبيقات الثقيلة الآن يمنعه من أن يسخن.",
    "Move out of the sun": "ابتعدي عن الشمس",
    "Never leave the phone in a parked car or on a sunny dashboard.": "لا تتركي الجوال في سيارة واقفة أو على التابلوه في الشمس.",
    "Keep the vents clear": "اتركي فتحات التهوية مفتوحة",
    "Use the laptop on a desk, not on a bed, blanket or your lap.": "استخدمي اللابتوب على طاولة، وليس على السرير أو البطانية أو الحضن.",
    "Take off the case": "انزعي الغطاء",
    "A thick case keeps the heat in.": "الغطاء السميك يحبس الحرارة.",
    "Put it on a cool, hard surface": "ضعيه على سطح بارد وصلب",
    "In the shade or an air-conditioned room, screen off.": "في الظل أو في غرفة مكيفة، والشاشة مطفأة.",
    "Turn on battery saver": "شغّلي وضع توفير البطارية",
    "It limits background work and processor speed.": "يقلل العمل في الخلفية وسرعة المعالج.",
    "Lower the brightness": "خففي السطوع",
    "The screen is one of the main heat sources.": "الشاشة من أكبر مصادر الحرارة.",
    "Do not put it in the fridge, freezer or water": "لا تضعيه في الثلاجة أو الفريزر أو الماء",
    "Sudden cold can leave water inside the device. Let it cool slowly.": "البرودة المفاجئة قد تترك ماء داخل الجهاز. اتركيه يبرد بهدوء.",
    "If the battery swells, smells or is too hot to hold": "إذا انتفخت البطارية أو طلعت منها رائحة أو صار لا يُمسك من الحرارة",
    "Stop using it and take it to a service centre.": "توقفي عن استخدامه وخذيه إلى مركز الصيانة.",
    "No action needed": "لا يلزم أي إجراء",
    "Keep it out of the sun and avoid gaming on the charger.": "أبعديه عن الشمس وتجنبي اللعب وهو على الشاحن.",
    "Keep an eye on it": "راقبيه",
    "Harara will warn you if it gets worse.": "حرارة سينبهك إذا زادت.",
})
