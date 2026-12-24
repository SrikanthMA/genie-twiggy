"""Genie's own words, used by the built-in engine in four languages.

A key may have a "~casual" twin, used when the customer writes casually ("yo", "bhai", "bro").
Where the twin has no line for a language, the plain line in that language is used.
"""

from contextvars import ContextVar

TONE: ContextVar[str] = ContextVar("tone", default="plain")

P: dict[str, dict[str, str]] = {
    "greet": {
        "en": "Hello {name}! I'm Genie. What are you in the mood for? A dish, a cuisine, a budget or a time limit is enough to start.",
        "hinglish": "Namaste {name}! Main Genie hoon. Aaj kya khane ka mann hai? Dish, cuisine, budget ya time bata dijiye, main dhoondh deta hoon.",
        "hi": "नमस्ते {name}! मैं जिनी हूँ। आज क्या खाने का मन है? कोई डिश, स्वाद, बजट या समय बता दीजिए।",
        "kn": "ನಮಸ್ಕಾರ {name}! ನಾನು ಜೀನಿ. ಇಂದು ಏನು ತಿನ್ನಲು ಇಷ್ಟ? ಒಂದು ತಿಂಡಿ, ರುಚಿ, ಬಜೆಟ್ ಅಥವಾ ಸಮಯ ಹೇಳಿ ಸಾಕು.",
    },
    "clarify": {
        "en": "Happy to help. What sounds good: something spicy, something light, a biryani, or a dessert?",
        "hinglish": "Zaroor! Kya pasand aayega: kuch teekha, kuch halka, biryani, ya kuch meetha?",
        "hi": "ज़रूर! क्या पसंद आएगा: कुछ तीखा, कुछ हल्का, बिरयानी, या कुछ मीठा?",
        "kn": "ಖಂಡಿತ! ಏನು ಇಷ್ಟ: ಖಾರದ್ದು, ಲಘುವಾದದ್ದು, ಬಿರಿಯಾನಿ, ಅಥವಾ ಸಿಹಿ?",
    },
    "quantity_of_what": {
        "en": "{n} of which dish? Your cart is empty, so tell me what you'd like and I'll find it.",
        "hinglish": "{n} kis dish ke? Aapka cart khaali hai, bataiye kya chahiye.",
        "hi": "{n} किस डिश के? आपका कार्ट खाली है, बताइए क्या चाहिए?",
        "kn": "ಯಾವ ತಿಂಡಿ {n} ಬೇಕು? ನಿಮ್ಮ ಕಾರ್ಟ್ ಖಾಲಿ ಇದೆ, ಏನು ಬೇಕು ಹೇಳಿ?",
    },
    "which_option": {
        "en": "Which one would you like: {names}?",
        "hinglish": "Kaunsa chahiye: {names}?",
        "hi": "कौन सा चाहिए: {names}?",
        "kn": "ಯಾವುದು ಬೇಕು: {names}?",
    },
    "which_item": {
        "en": "Which item do you mean: {names}?",
        "hinglish": "Cart mein se kaunsa: {names}?",
        "hi": "कार्ट में से कौन सा: {names}?",
        "kn": "ಕಾರ್ಟ್‌ನಲ್ಲಿ ಯಾವುದು: {names}?",
    },
    "options": {
        "en": "Here is what fits best. Which one would you like?",
        "hinglish": "Yeh sabse achhe options hain. Kaunsa chahiye?",
        "hi": "ये सबसे अच्छे विकल्प हैं। कौन सा चाहिए?",
        "kn": "ಇವು ಹೊಂದುವ ಅತ್ಯುತ್ತಮ ಆಯ್ಕೆಗಳು. ಯಾವುದು ಬೇಕು?",
    },
    "option_line": {
        "en": "{i}. {dish} from {place}, ₹{price}, about {eta} minutes",
        "hinglish": "{i}. {place} se {dish}, ₹{price}, lagbhag {eta} minute",
        "hi": "{i}. {place} से {dish}, ₹{price}, लगभग {eta} मिनट",
        "kn": "{i}. {place} ನಿಂದ {dish}, ₹{price}, ಸುಮಾರು {eta} ನಿಮಿಷ",
    },
    "unsafe": {
        "en": "I left that out to keep you safe. {why}",
        "hinglish": "Aapki safety ke liye maine woh nahi dikhaya. {why}",
        "hi": "आपकी सुरक्षा के लिए मैंने वह नहीं दिखाया। {why}",
        "kn": "ನಿಮ್ಮ ಸುರಕ್ಷತೆಗಾಗಿ ಅದನ್ನು ತೋರಿಸಿಲ್ಲ. {why}",
    },
    "instead": {
        "en": "These are safe for you instead. Which one would you like?",
        "hinglish": "Iske badle yeh aapke liye theek hain. Kaunsa chahiye?",
        "hi": "इसके बदले ये आपके लिए ठीक हैं। कौन सा चाहिए?",
        "kn": "ಅದರ ಬದಲು ಇವು ನಿಮಗೆ ಸೂಕ್ತ. ಯಾವುದು ಬೇಕು?",
    },
    "none_match": {
        "en": "I couldn't find {what} in {city}.",
        "hinglish": "{city} mein {what} nahi mila.",
        "hi": "{city} में {what} नहीं मिला।",
        "kn": "{city} ನಲ್ಲಿ {what} ಸಿಗಲಿಲ್ಲ.",
    },
    "closest": {
        "en": "The closest I have is this. Does one of these work?",
        "hinglish": "Sabse kareeb yeh hain. Inmein se koi chalega?",
        "hi": "सबसे करीब ये हैं। इनमें से कोई चलेगा?",
        "kn": "ಹತ್ತಿರದ ಆಯ್ಕೆಗಳು ಇವು. ಇವುಗಳಲ್ಲಿ ಒಂದು ಆಗುತ್ತದೆಯೇ?",
    },
    "nothing": {
        "en": "Would you like to raise the budget, allow more time, or try another kind of food?",
        "hinglish": "Budget badhayein, thoda zyada time dein, ya kuch aur try karein?",
        "hi": "बजट बढ़ाएँ, थोड़ा ज़्यादा समय दें, या कुछ और देखें?",
        "kn": "ಬಜೆಟ್ ಹೆಚ್ಚಿಸೋಣವೇ, ಹೆಚ್ಚು ಸಮಯ ಕೊಡೋಣವೇ, ಅಥವಾ ಬೇರೆ ಏನಾದರೂ ನೋಡೋಣವೇ?",
    },
    "preview": {
        "en": "Here's your order: {items} from {place}. Total ₹{total}, about {eta} minutes to {address}.{warn} Shall I place it? Say yes to confirm.",
        "hinglish": "Aapka order: {place} se {items}. Total ₹{total}, lagbhag {eta} minute mein {address}.{warn} Order kar doon? Haan boliye.",
        "hi": "आपका ऑर्डर: {place} से {items}। कुल ₹{total}, लगभग {eta} मिनट में {address}।{warn} ऑर्डर कर दूँ? हाँ कहिए।",
        "kn": "ನಿಮ್ಮ ಆರ್ಡರ್: {place} ನಿಂದ {items}. ಒಟ್ಟು ₹{total}, ಸುಮಾರು {eta} ನಿಮಿಷದಲ್ಲಿ {address}.{warn} ಆರ್ಡರ್ ಮಾಡಲೇ? ಹೌದು ಎಂದು ಹೇಳಿ.",
    },
    "ask": {
        "en": "Say yes to place this order for ₹{total}.",
        "hinglish": "₹{total} ka yeh order karne ke liye haan boliye.",
        "hi": "₹{total} का यह ऑर्डर करने के लिए हाँ कहिए।",
        "kn": "₹{total} ಆರ್ಡರ್ ಮಾಡಲು ಹೌದು ಎಂದು ಹೇಳಿ.",
    },
    "over_budget": {
        "en": " That is over your usual ₹{budget} budget.",
        "hinglish": " Yeh aapke ₹{budget} budget se zyada hai.",
        "hi": " यह आपके ₹{budget} बजट से ज़्यादा है।",
        "kn": " ಇದು ನಿಮ್ಮ ₹{budget} ಬಜೆಟ್‌ಗಿಂತ ಹೆಚ್ಚು.",
    },
    "budget_check": {
        "en": "Before I place it: ₹{total} is over your ₹{budget} budget. Go ahead anyway?",
        "hinglish": "Order se pehle: ₹{total} aapke ₹{budget} budget se zyada hai. Phir bhi kar doon?",
        "hi": "ऑर्डर से पहले: ₹{total} आपके ₹{budget} बजट से ज़्यादा है। फिर भी कर दूँ?",
        "kn": "ಆರ್ಡರ್ ಮಾಡುವ ಮೊದಲು: ₹{total} ನಿಮ್ಮ ₹{budget} ಬಜೆಟ್‌ಗಿಂತ ಹೆಚ್ಚು. ಆದರೂ ಮಾಡಲೇ?",
    },
    "high_value": {
        "en": "One more check: ₹{total} is above ₹2,000. Do you want me to place this order?",
        "hinglish": "Ek baar aur pakka kar lein: ₹{total}, ₹2,000 se zyada hai. Order kar doon?",
        "hi": "एक बार और पक्का कर लें: ₹{total}, ₹2,000 से ज़्यादा है। ऑर्डर कर दूँ?",
        "kn": "ಮತ್ತೊಮ್ಮೆ ಖಚಿತಪಡಿಸಿ: ₹{total}, ₹2,000 ಕ್ಕಿಂತ ಹೆಚ್ಚು. ಆರ್ಡರ್ ಮಾಡಲೇ?",
    },
    "over_limit": {
        "en": "That comes to ₹{total}, above the ₹{limit} you asked for, so I haven't gone further. Shall I raise the limit to ₹{total}?",
        "hinglish": "Yeh ₹{total} hota hai, aapki ₹{limit} limit se zyada. Limit ₹{total} kar doon?",
        "hi": "यह ₹{total} होता है, आपकी ₹{limit} सीमा से ज़्यादा। सीमा ₹{total} कर दूँ?",
        "kn": "ಇದು ₹{total} ಆಗುತ್ತದೆ, ನೀವು ಹೇಳಿದ ₹{limit} ಮಿತಿಗಿಂತ ಹೆಚ್ಚು. ಮಿತಿಯನ್ನು ₹{total} ಮಾಡಲೇ?",
    },
    "placed": {
        "en": "Done. {place} has your order for ₹{total}. It should reach you in about {eta} minutes, and I'll show each step here.",
        "hinglish": "Ho gaya! {place} ko aapka ₹{total} ka order mil gaya. Lagbhag {eta} minute mein pahunchega.",
        "hi": "हो गया! {place} को आपका ₹{total} का ऑर्डर मिल गया। लगभग {eta} मिनट में पहुँचेगा।",
        "kn": "ಆಯಿತು! {place} ಗೆ ನಿಮ್ಮ ₹{total} ಆರ್ಡರ್ ತಲುಪಿದೆ. ಸುಮಾರು {eta} ನಿಮಿಷದಲ್ಲಿ ಬರುತ್ತದೆ.",
    },
    "declined": {
        "en": "No problem, nothing was ordered. Your cart is as you left it. What would you like to change?",
        "hinglish": "Koi baat nahi, kuch order nahi hua. Cart waise hi hai. Kya badalna hai?",
        "hi": "कोई बात नहीं, कुछ ऑर्डर नहीं हुआ। कार्ट वैसा ही है। क्या बदलना है?",
        "kn": "ಪರವಾಗಿಲ್ಲ, ಏನೂ ಆರ್ಡರ್ ಆಗಿಲ್ಲ. ಕಾರ್ಟ್ ಹಾಗೆಯೇ ಇದೆ. ಏನು ಬದಲಿಸಬೇಕು?",
    },
    "changed": {
        "en": "Something changed since that preview, so here is the current one.",
        "hinglish": "Preview ke baad kuch badal gaya, yeh naya preview hai.",
        "hi": "प्रीव्यू के बाद कुछ बदल गया, यह नया प्रीव्यू है।",
        "kn": "ಪ್ರಿವ್ಯೂ ನಂತರ ಏನೋ ಬದಲಾಗಿದೆ, ಇದು ಹೊಸ ಪ್ರಿವ್ಯೂ.",
    },
    "replace": {
        "en": "Your cart has dishes from {current}. One order comes from one restaurant. Shall I empty it and start with {dish}?",
        "hinglish": "Cart mein {current} ki dishes hain. Ek order ek hi restaurant se hota hai. Cart khaali karke {dish} daal doon?",
        "hi": "कार्ट में {current} की डिश हैं। एक ऑर्डर एक ही रेस्टोरेंट से होता है। कार्ट खाली करके {dish} डाल दूँ?",
        "kn": "ಕಾರ್ಟ್‌ನಲ್ಲಿ {current} ತಿಂಡಿಗಳಿವೆ. ಒಂದು ಆರ್ಡರ್ ಒಂದೇ ರೆಸ್ಟೋರೆಂಟ್‌ನಿಂದ. ಕಾರ್ಟ್ ಖಾಲಿ ಮಾಡಿ {dish} ಸೇರಿಸಲೇ?",
    },
    "empty": {
        "en": "Your cart is empty. What would you like to eat?",
        "hinglish": "Aapka cart khaali hai. Kya khana hai?",
        "hi": "आपका कार्ट खाली है। क्या खाना है?",
        "kn": "ನಿಮ್ಮ ಕಾರ್ಟ್ ಖಾಲಿ ಇದೆ. ಏನು ತಿನ್ನಬೇಕು?",
    },
    "cart": {
        "en": "In your cart: {items} from {place}, ₹{total}. Say “checkout” when you're ready.",
        "hinglish": "Cart mein: {place} se {items}, ₹{total}. Tayyar hon to “checkout” boliye.",
        "hi": "कार्ट में: {place} से {items}, ₹{total}। तैयार हों तो “checkout” कहिए।",
        "kn": "ಕಾರ್ಟ್‌ನಲ್ಲಿ: {place} ನಿಂದ {items}, ₹{total}. ಸಿದ್ಧವಾದಾಗ “checkout” ಎನ್ನಿ.",
    },
    "removed": {
        "en": "Removed {dish}.",
        "hinglish": "{dish} hata diya.",
        "hi": "{dish} हटा दिया।",
        "kn": "{dish} ತೆಗೆದಿದ್ದೇನೆ.",
    },
    "not_in_cart": {
        "en": "That isn't in your cart. You have {names}. Which one should I change?",
        "hinglish": "Woh cart mein nahi hai. Aapke paas {names} hai. Kaunsa badloon?",
        "hi": "वह कार्ट में नहीं है। आपके पास {names} है। कौन सा बदलूँ?",
        "kn": "ಅದು ಕಾರ್ಟ್‌ನಲ್ಲಿ ಇಲ್ಲ. ನಿಮ್ಮಲ್ಲಿ {names} ಇದೆ. ಯಾವುದು ಬದಲಿಸಲಿ?",
    },
    "swap_options": {
        "en": "In place of {dish}, {place} also makes these. Which one?",
        "hinglish": "{dish} ki jagah {place} mein yeh bhi hain. Kaunsa?",
        "hi": "{dish} की जगह {place} में ये भी हैं। कौन सा?",
        "kn": "{dish} ಬದಲು {place} ನಲ್ಲಿ ಇವೂ ಇವೆ. ಯಾವುದು?",
    },
    "swap_none": {
        "en": "{place} has nothing that fits in place of {dish}. Shall I look at other restaurants?",
        "hinglish": "{place} mein {dish} ki jagah kuch fit nahi hota. Doosre restaurants dekhoon?",
        "hi": "{place} में {dish} की जगह कुछ नहीं मिला। दूसरे रेस्टोरेंट देखूँ?",
        "kn": "{dish} ಬದಲು {place} ನಲ್ಲಿ ಸೂಕ್ತವಾದದ್ದು ಇಲ್ಲ. ಬೇರೆ ರೆಸ್ಟೋರೆಂಟ್ ನೋಡಲೇ?",
    },
    "status": {
        "en": "Your order from {place} is {status}.",
        "hinglish": "{place} se aapka order: {status}.",
        "hi": "{place} से आपका ऑर्डर: {status}।",
        "kn": "{place} ನಿಂದ ನಿಮ್ಮ ಆರ್ಡರ್: {status}.",
    },
    "cancelled": {
        "en": "Your order from {place} is cancelled.",
        "hinglish": "{place} ka order cancel ho gaya.",
        "hi": "{place} का ऑर्डर रद्द हो गया।",
        "kn": "{place} ಆರ್ಡರ್ ರದ್ದಾಗಿದೆ.",
    },
    "no_orders": {
        "en": "I don't see an order on your account yet. What would you like to eat?",
        "hinglish": "Abhi tak koi order nahi hai. Kya khana hai?",
        "hi": "अभी तक कोई ऑर्डर नहीं है। क्या खाना है?",
        "kn": "ಇನ್ನೂ ಯಾವುದೇ ಆರ್ಡರ್ ಇಲ್ಲ. ಏನು ತಿನ್ನಬೇಕು?",
    },
    "cleared": {
        "en": "Your cart is empty now. What would you like instead?",
        "hinglish": "Cart khaali kar diya. Ab kya chahiye?",
        "hi": "कार्ट खाली कर दिया। अब क्या चाहिए?",
        "kn": "ಕಾರ್ಟ್ ಖಾಲಿ ಮಾಡಿದ್ದೇನೆ. ಈಗ ಏನು ಬೇಕು?",
    },
    "usual": {
        "en": "Your usual from {place} is {items}. Shall I add it to your cart?",
        "hinglish": "{place} se aapka usual: {items}. Cart mein daal doon?",
        "hi": "{place} से आपका पसंदीदा: {items}। कार्ट में डाल दूँ?",
        "kn": "{place} ನಿಂದ ನಿಮ್ಮ ಮಾಮೂಲಿ: {items}. ಕಾರ್ಟ್‌ಗೆ ಸೇರಿಸಲೇ?",
    },
    "no_usual": {
        "en": "I don't have a usual order for you{place} yet. What would you like today?",
        "hinglish": "Abhi tak aapka koi usual order{place} nahi hai. Aaj kya chahiye?",
        "hi": "अभी तक आपका कोई पसंदीदा ऑर्डर{place} नहीं है। आज क्या चाहिए?",
        "kn": "ನಿಮ್ಮ ಮಾಮೂಲಿ ಆರ್ಡರ್{place} ಇನ್ನೂ ಇಲ್ಲ. ಇಂದು ಏನು ಬೇಕು?",
    },
    "thanks": {
        "en": "Any time. Enjoy your meal!",
        "hinglish": "Shukriya! Mazze se khaiye.",
        "hi": "धन्यवाद! मज़े से खाइए।",
        "kn": "ಧನ್ಯವಾದ! ಊಟ ಆನಂದಿಸಿ.",
    },
    "unverified": {
        "en": "Our menu data doesn't record {names}, so I can't confirm that any dish is safe for you, and I won't guess. Please check with the restaurant directly.",
        "hinglish": "Hamare menu data mein {names} ki jaankari nahi hai, isliye main kisi dish ko safe nahi keh sakta. Seedhe restaurant se pooch lijiye.",
        "hi": "हमारे मेन्यू में {names} की जानकारी नहीं है, इसलिए मैं किसी डिश को सुरक्षित नहीं कह सकता। कृपया सीधे रेस्टोरेंट से पूछें।",
        "kn": "ನಮ್ಮ ಮೆನು ಮಾಹಿತಿಯಲ್ಲಿ {names} ದಾಖಲಾಗಿಲ್ಲ, ಆದ್ದರಿಂದ ಯಾವುದೇ ತಿಂಡಿ ಸುರಕ್ಷಿತ ಎಂದು ಹೇಳಲಾರೆ. ದಯವಿಟ್ಟು ರೆಸ್ಟೋರೆಂಟ್ ಅನ್ನು ನೇರವಾಗಿ ಕೇಳಿ.",
    },
    "not_available": {
        "en": "That one isn't on the list any more. Here is a fresh look.",
        "hinglish": "Woh option ab nahi hai. Phir se dekhte hain.",
        "hi": "वह विकल्प अब नहीं है। फिर से देखते हैं।",
        "kn": "ಆ ಆಯ್ಕೆ ಈಗ ಇಲ್ಲ. ಮತ್ತೆ ನೋಡೋಣ.",
    },
}

P.update({
    "options~casual": {"en": "Say less. Here's what I'd go for:", "hinglish": "Ho jayega! Yeh dekho:"},
    "near_cheap": {
        "en": "The cheapest picks close to you:", "hinglish": "Aapke paas sabse saste options:",
        "hi": "आपके पास सबसे सस्ते विकल्प:", "kn": "ನಿಮ್ಮ ಹತ್ತಿರ ಅತ್ಯಂತ ಕಡಿಮೆ ಬೆಲೆಯವು:",
    },
    "near_cheap~casual": {"en": "Say no more! Cheapest stuff close to you:", "hinglish": "Ho jayega bhai! Paas mein sabse sasta yeh hai:"},
    "all_line": {
        "en": "That's my top three. All {n} are in the list below.",
        "hinglish": "Yeh mere top teen hain. Saare {n} neeche list mein hain.",
        "hi": "ये मेरे टॉप तीन हैं। सभी {n} नीचे सूची में हैं।",
        "kn": "ಇವು ನನ್ನ ಮೊದಲ ಮೂರು. ಎಲ್ಲಾ {n} ಕೆಳಗಿನ ಪಟ್ಟಿಯಲ್ಲಿವೆ.",
    },
    "all_line~casual": {"en": "Those are my top three. Want to see the lot? All {n} are right below.", "hinglish": "Yeh top teen hain. Saare {n} neeche dekh lo."},
    "near": {"en": "Closest to you:", "hinglish": "Aapke sabse paas:", "hi": "आपके सबसे पास:", "kn": "ನಿಮಗೆ ಅತ್ಯಂತ ಹತ್ತಿರ:"},
    "near~casual": {"en": "Right around the corner:", "hinglish": "Bilkul paas mein:"},
    "cheap": {"en": "Easiest on the wallet:", "hinglish": "Sabse saste options:", "hi": "सबसे सस्ते विकल्प:", "kn": "ಕಡಿಮೆ ಬೆಲೆಯವು:"},
    "cheap~casual": {"en": "Budget picks, coming right up:", "hinglish": "Budget mein yeh rahe:"},
    "clarify~casual": {
        "en": "I got you. What are you craving: something spicy, something light, a biryani, or something sweet?",
        "hinglish": "Tension mat lo! Kya khane ka mann hai: teekha, halka, biryani ya kuch meetha?",
    },
    "greet~casual": {"en": "Yo {name}! Genie here. What are we eating today?", "hinglish": "Arre {name}! Bolo, aaj kya khana hai?"},
    "placed~casual": {
        "en": "Done and done! {place} has it, ₹{total}, about {eta} minutes out. I'll keep you posted right here.",
        "hinglish": "Ho gaya bhai! {place} ne order le liya, ₹{total}, lagbhag {eta} minute mein aayega.",
    },
    "preview~casual": {
        "en": "Here's the order: {items} from {place}. ₹{total}, about {eta} minutes to {address}.{warn} Want me to lock it in? Just say yes.",
        "hinglish": "Order ready hai: {place} se {items}. ₹{total}, lagbhag {eta} minute mein {address}.{warn} Kar doon? Haan bolo.",
    },
    "declined~casual": {"en": "No worries, nothing's ordered. Your cart's still there. What should we change?", "hinglish": "Koi na, kuch order nahi hua. Cart waisa hi hai. Kya badlein?"},
    "thanks~casual": {"en": "Anytime! Enjoy the food.", "hinglish": "Arre koi baat nahi! Maze se khao."},
    "smalltalk": {
        "en": "All good here, thanks for asking. I'm Genie, Twiggy's food assistant: I find dishes that suit you and order only when you say yes. What are you in the mood for?",
        "hinglish": "Main badhiya hoon! Main Genie hoon, Twiggy ka food assistant. Aapke liye sahi khana dhoondhta hoon aur aapke haan bolne par hi order karta hoon. Aaj kya khaoge?",
        "hi": "मैं बढ़िया हूँ! मैं जिनी हूँ, ट्विगी का फ़ूड असिस्टेंट। आपके लिए सही खाना ढूँढता हूँ और आपके हाँ कहने पर ही ऑर्डर करता हूँ। आज क्या खाएँगे?",
        "kn": "ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ! ನಾನು ಜೀನಿ, ಟ್ವಿಗ್ಗಿಯ ಆಹಾರ ಸಹಾಯಕ. ನಿಮಗೆ ಸರಿಯಾದ ತಿಂಡಿ ಹುಡುಕುತ್ತೇನೆ, ನೀವು ಹೌದು ಎಂದಾಗ ಮಾತ್ರ ಆರ್ಡರ್ ಮಾಡುತ್ತೇನೆ. ಇಂದು ಏನು ತಿನ್ನೋಣ?",
    },
    "smalltalk~casual": {
        "en": "Doing great, thinking about food as usual. I'm Genie: I find you something good and order it the moment you say yes. What are you craving?",
        "hinglish": "Ekdum mast! Main Genie hoon, bas khana dhoondhta hoon aur tum haan bolo to order kar deta hoon. Kya khane ka mann hai?",
    },
})

STATUS = {
    "PLACED": {"en": "placed", "hinglish": "place ho gaya", "hi": "दर्ज हो गया", "kn": "ದಾಖಲಾಗಿದೆ"},
    "ACCEPTED": {"en": "accepted by the kitchen", "hinglish": "kitchen ne accept kar liya", "hi": "रसोई ने स्वीकार किया", "kn": "ಅಡುಗೆಮನೆ ಒಪ್ಪಿದೆ"},
    "PREPARING": {"en": "being cooked", "hinglish": "ban raha hai", "hi": "बन रहा है", "kn": "ತಯಾರಾಗುತ್ತಿದೆ"},
    "OUT_FOR_DELIVERY": {"en": "out for delivery", "hinglish": "raaste mein hai", "hi": "रास्ते में है", "kn": "ದಾರಿಯಲ್ಲಿದೆ"},
    "DELIVERED": {"en": "delivered", "hinglish": "pahunch gaya", "hi": "पहुँच गया", "kn": "ತಲುಪಿದೆ"},
    "CANCELLED": {"en": "cancelled", "hinglish": "cancel ho gaya", "hi": "रद्द", "kn": "ರದ್ದಾಗಿದೆ"},
}  # fmt: skip


def say(lang: str, key: str, **values) -> str:
    row = P[key]
    values = {k: f"{v:,}" if isinstance(v, int) else v for k, v in values.items()}
    casual = P.get(f"{key}~casual") if TONE.get() == "casual" else None
    if casual and lang in casual:
        row = casual
    return row.get(lang, row["en"]).format(**values)
