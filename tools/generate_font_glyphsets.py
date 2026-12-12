#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generates CJK, Hangul, and symbol glyphsets for LVGL fonts from the Music Assistant library."""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import logging
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

freetype: Any = None
try:
    freetype = importlib.import_module("freetype")
except ImportError:
    pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
_LOGGER = logging.getLogger("generate_font_glyphsets")

# 2,136 Official Japanese Regular-Use (Joyo) Kanji
JOYO_KANJI: str = (
    "一丁七万丈三上下不与且世丘丙両並中串丸丹主丼久乏乗乙九乞乱乳乾亀了予争事二互五井亜亡交享京亭人仁今介仏仕他付仙代令以仮仰"
    "仲件任企伎伏伐休会伝伯伴伸伺似但位低住佐体何余作佳併使例侍供依価侮侯侵侶便係促俊俗保信修俳俵俸俺倉個倍倒候借倣値倫倹偉偏"
    "停健側偵偶偽傍傑傘備催傲債傷傾僅働像僕僚僧儀億儒償優元兄充兆先光克免児党入全八公六共兵具典兼内円冊再冒冗写冠冥冬冶冷凄准"
    "凍凝凡処凶凸凹出刀刃分切刈刊刑列初判別利到制刷券刹刺刻則削前剖剛剣剤剥副剰割創劇力功加劣助努励労効劾勃勅勇勉動勘務勝募勢"
    "勤勧勲勾匂包化北匠匹区医匿十千升午半卑卒卓協南単博占印危即却卵卸厄厘厚原厳去参又及友双反収叔取受叙口古句叫召可台叱史右号"
    "司各合吉同名后吏吐向君吟否含吸吹呂呈呉告周呪味呼命和咲咽哀品員哲哺唄唆唇唐唯唱唾商問啓善喉喚喜喝喩喪喫営嗅嗣嘆嘱嘲器噴嚇"
    "囚四回因団困囲図固国圏園土圧在地坂均坊坑坪垂型垣埋城域執培基埼堀堂堅堆堕堤堪報場塀塁塊塑塔塗塚塞塡塩塾境墓増墜墨墳墾壁壇"
    "壊壌士壮声壱売変夏夕外多夜夢大天太夫央失奇奈奉奏契奔奥奨奪奮女奴好如妃妄妊妖妙妥妨妬妹妻姉始姓委姫姻姿威娘娠娯婆婚婦婿媒"
    "媛嫁嫉嫌嫡嬢子孔字存孝季孤学孫宅宇守安完宗官宙定宛宜宝実客宣室宮宰害宴宵家容宿寂寄密富寒寛寝察寡寧審寮寸寺対寿封専射将尉"
    "尊尋導小少尚就尺尻尼尽尾尿局居屈届屋展属層履屯山岐岡岩岬岳岸峠峡峰島崇崎崖崩嵐川州巡巣工左巧巨差己巻巾市布帆希帝帥師席帯"
    "帰帳常帽幅幕幣干平年幸幹幻幼幽幾庁広床序底店府度座庫庭庶康庸廃廉廊延廷建弁弄弊式弐弓弔引弟弥弦弧弱張強弾当彙形彩彫彰影役"
    "彼往征径待律後徐徒従得御復循微徳徴徹心必忌忍志忘忙応忠快念怒怖思怠急性怨怪恋恐恒恣恥恨恩恭息恵悔悟悠患悦悩悪悲悼情惑惜惧"
    "惨惰想愁愉意愚愛感慄慈態慌慎慕慢慣慨慮慰慶憂憎憤憧憩憬憲憶憾懇懐懲懸成我戒戚戦戯戴戸戻房所扇扉手才打払扱扶批承技抄把抑投"
    "抗折抜択披抱抵抹押抽担拉拍拐拒拓拘拙招拝拠拡括拭拳拶拷拾持指挑挙挟挨挫振挿捉捕捗捜捨据捻掃授掌排掘掛採探接控推措掲描提揚"
    "換握揮援揺損搬搭携搾摂摘摩摯撃撤撮撲擁操擦擬支改攻放政故敏救敗教敢散敬数整敵敷文斉斎斑斗料斜斤斥斬断新方施旅旋族旗既日旦"
    "旧旨早旬旺昆昇明易昔星映春昧昨昭是昼時晩普景晴晶暁暇暑暖暗暦暫暮暴曇曖曜曲更書曹曽替最月有服朕朗望朝期木未末本札朱朴机朽"
    "杉材村束条来杯東松板析枕林枚果枝枠枢枯架柄某染柔柱柳柵査柿栃栄栓校株核根格栽桁桃案桑桜桟梅梗梨械棄棋棒棚棟森棺椅植椎検業"
    "極楷楼楽概構様槽標模権横樹橋機欄欠次欧欲欺款歌歓止正武歩歯歳歴死殉殊残殖殴段殺殻殿毀母毎毒比毛氏民気水氷永氾汁求汎汗汚江"
    "池汰決汽沃沈沖沙没沢河沸油治沼沿況泉泊泌法泡波泣泥注泰泳洋洗洞津洪活派流浄浅浜浦浪浮浴海浸消涙涯液涼淑淡淫深混添清渇済渉"
    "渋渓減渡渦温測港湖湧湯湾湿満源準溝溶溺滅滋滑滝滞滴漁漂漆漏演漠漢漫漬漸潔潜潟潤潮潰澄激濁濃濫濯瀬火灯灰災炉炊炎炭点為烈無"
    "焦然焼煎煙照煩煮熊熟熱燃燥爆爪爵父爽片版牙牛牧物牲特犠犬犯状狂狙狩独狭猛猟猫献猶猿獄獣獲玄率玉王玩珍珠班現球理琴瑠璃璧環"
    "璽瓦瓶甘甚生産用田由甲申男町画界畏畑畔留畜畝略番異畳畿疎疑疫疲疾病症痕痘痛痢痩痴瘍療癒癖発登白百的皆皇皮皿盆益盗盛盟監盤"
    "目盲直相盾省眉看県真眠眺眼着睡督睦瞬瞭瞳矛矢知短矯石砂研砕砲破硝硫硬碁碑確磁磨礁礎示礼社祈祉祖祝神祥票祭禁禅禍福秀私秋科"
    "秒秘租秩称移程税稚種稲稼稽稿穀穂積穏穫穴究空突窃窒窓窟窮窯立竜章童端競竹笑笛符第筆等筋筒答策箇箋算管箱箸節範築篤簡簿籍籠"
    "米粉粋粒粗粘粛粧精糖糧糸系糾紀約紅紋納純紙級紛素紡索紫累細紳紹紺終組経結絞絡給統絵絶絹継続維綱網綻綿緊総緑緒線締編緩緯練"
    "緻縁縄縛縦縫縮績繁繊織繕繭繰缶罪置罰署罵罷羅羊美羞群羨義羽翁翌習翻翼老考者耐耕耗耳聖聞聴職肉肌肖肘肝股肢肥肩肪肯育肺胃胆"
    "背胎胞胴胸能脂脅脇脈脊脚脱脳腎腐腕腫腰腸腹腺膚膜膝膨膳臆臓臣臨自臭至致臼興舌舎舗舞舟航般舶舷船艇艦良色艶芋芝芯花芳芸芽苗"
    "苛若苦英茂茎茨茶草荒荘荷菊菌菓菜華萎落葉著葛葬蒸蓄蓋蔑蔵蔽薄薦薪薫薬藍藤藩藻虎虐虚虜虞虫虹蚊蚕蛇蛍蛮蜂蜜融血衆行術街衛衝"
    "衡衣表衰衷袋袖被裁裂装裏裕補裸製裾複褐褒襟襲西要覆覇見規視覚覧親観角解触言訂訃計討訓託記訟訪設許訳訴診証詐詔評詞詠詣試詩"
    "詮詰話該詳誇誉誌認誓誕誘語誠誤説読誰課調談請論諦諧諭諮諸諾謀謁謄謎謙講謝謡謹識譜警議譲護谷豆豊豚象豪貌貝貞負財貢貧貨販貪"
    "貫責貯貴買貸費貼貿賀賂賃賄資賊賓賛賜賞賠賢賦質賭購贈赤赦走赴起超越趣足距跡路跳践踊踏踪蹴躍身車軌軍軒軟転軸軽較載輝輩輪輸"
    "轄辛辞辣辱農辺込迅迎近返迫迭述迷追退送逃逆透逐逓途通逝速造連逮週進逸遂遅遇遊運遍過道達違遜遠遡遣適遭遮遵遷選遺避還那邦邪"
    "邸郊郎郡部郭郵郷都酌配酎酒酔酢酪酬酵酷酸醒醜醸采釈里重野量金釜針釣鈍鈴鉄鉛鉢鉱銀銃銅銘銭鋭鋳鋼錠錦錬錮錯録鍋鍛鍵鎌鎖鎮鏡"
    "鐘鑑長門閉開閑間関閣閥閲闇闘阜阪防阻附降限陛院陣除陥陪陰陳陵陶陸険陽隅隆隊階随隔隙際障隠隣隷隻雄雅集雇雌雑離難雨雪雰雲零"
    "雷電需震霊霜霧露青静非面革靴韓音韻響頂頃項順須預頑頒頓領頭頰頻頼題額顎顔顕願類顧風飛食飢飯飲飼飽飾餅養餌餓館首香馬駄駅駆"
    "駐駒騎騒験騰驚骨骸髄高髪鬱鬼魂魅魔魚鮮鯨鳥鳴鶏鶴鹿麓麗麦麺麻黄黒黙鼓鼻齢"
)

# 864 Official Japanese Jinmeiyo (Name-Use) Kanji
JINMEIYO_KANJI: str = (
    "丑丞乃之乎乘也云亘亙些亞亥亦亨亮仔伊伍伶伽佃佑佛侃來侑俄俐俠俣俱倖倦倭偲傭傳僞價儉儲允兎兒兜其冨冴凉凌凛凜凧凪凰凱函剩劉"
    "劍劫勁勒勳勺勿匁匡卜卯卷卽卿厨厩叉叡叢只叶吞吻吾哉哨哩啄喋喧喬單喰嘉嘗嘩噂噌嚴圃圈國圓團圭坐坦埜埴堯堰堵堺塙增壕壘壞壬壯"
    "壽夷奄奎套奧奬姥姪娃娩嬉孃孜孟宋宏宕宥寅寓寢實寬寵將專尖尤尭屑峨峯峻峽崚嵩嵯嶋嶺巌巖巢巫已巳巴巷巽帖帶幌幡庄庇庚庵廟廣廳"
    "廻廿弘弛彈彌彗彦彪彬從徠徵德徽忽怜恆恕恢恰悉悌惇惚惟惠惡惣惹惺愼慧憐應懷戊或戟戰戲托拂拔拜按挺挽捧捲捷捺掠掬揃揭搖搜摑摺"
    "撒撞撫播撰擊擢攝收敍敦斐斡斧斯於旭昂昊昌昏昴晃晄晋晏晒晚晝晟晦晨智暉暢曆曉曙曝曳曾朋朔李杏杖杜杭杵杷枇柊柏柑柘柚柴柾栖栗"
    "栞桂桐桔桧桶梁梓梛條梢梧梯梶棲椀椋椛椰椿楊楓楕楚楠楢楯榊榎榛榮槇槌槍槙槻樂樋樟樣樫樺樽橘橙橫檀檎檜檢櫂櫓櫛櫻欣欽歎此步歷"
    "殆毅每毘毬氣汀汐汝汲沌沓沫洛洲洵洸浩浬涉淀淋淚淨淳淵渚渥渴渾湊湘湛溜溢溫滉滯漕漣漱澁澪濕濡瀕瀧瀨灘灸灼烏焚焰煉煌煤熙燈燎"
    "燒燕燦燭燿爭爲爾牒牟牡牽犀狀狹狼猪獅獸玖玲珀珂珈珊琉琢琥琳琵琶瑚瑛瑞瑳瑶瓜瓢甥甫畠畢疊疋疏瘦皐皓盃盜盡眞眸瞥矩砥砦砧硯碎"
    "碓碗碧碩磐磯祁祇祐祕祢祷祿禄禎禪禮禰禱禽禾秤秦稀稔稜稟稻穗穣穰穹穿窄窪窺竣竪竺竿笈笙笠笹筈筑箔箕篇篠簞簾籾粟粥粹糊紐紗紘"
    "紬絃絆絢綜綠綴綸綺綾緋緖緣縞縣縱繡繫纂纏纖羚翔翠耀而耶耽聡聽肇肋肴胡胤脩脹腔膏臟臥與舜舵芙芥芦芭芹苑苔苺茄茅茉茜茸荻莉莊"
    "莞莫菅菖菩菫菱萄萊萌萠萩萬萱葡董葦葵葺蒐蒔蒙蒲蒼蓉蓑蓬蓮蔓蔣蔦蔭蕃蕉蕎蕗蕨蕪蕾薗薙薩薰藁藏藝藥蘇蘭虛蝦蝶螺蟬蟹蠟衞衿袈袴"
    "裝裟裡裳襖覽訊訣註詢詫誼諄諏諒諺謂謠讃讓豹貰賑賣賴赳跨蹄蹟輔輯輿轉轟辰辻辿迂迄迦迪逗這逞逢遁遙遥遼邑郁郞鄭酉醇醉醍醐醬釀"
    "釉釘釧銑鋒鋸錄錆錐錘錫鍊鍬鎧鎭鑄閃閏閤阿陀陷隈險隼雀雁雛雜雫霞靖靜鞄鞍鞘鞠鞭頁頌頗顚顯颯飜饗馨馳馴駈駕駿騷驍驗髮魁魯鮎鯉"
    "鯛鰯鱒鱗鳩鳳鳶鴨鴻鵜鵬鷄鷗鷲鷹鷺麒麟麿黃黎黑默黛鼎齊龍欄廊朗虜類猪神祥福諸都侮僧勉勤卑嘆器墨層悔憎懲敏暑梅海渚漢煮琢碑社"
    "祉祈祐祖祝禍禎穀突節練繁署者臭著視謁謹賓贈逸難響"
)

# 3,500 Tier-1 Common Standard Chinese Characters (Tongyong Guifan Hanzi)
HANZI_TIER1: str = (
    "一乙二十丁厂七卜八人入儿匕几九刁了刀力乃又三干于亏工土士才下寸大丈与万上小口山巾千乞川亿个夕久么勺凡丸及广亡门丫义之尸己"
    "已巳弓子卫也女刃飞习叉马乡丰王开井天夫元无云专丐扎艺木五支厅不犬太区历歹友尤匹车巨牙屯戈比互切瓦止少曰日中贝冈内水见午牛"
    "手气毛壬升夭长仁什片仆化仇币仍仅斤爪反介父从仑今凶分乏公仓月氏勿欠风丹匀乌勾凤六文亢方火为斗忆计订户认冗讥心尺引丑巴孔队"
    "办以允予邓劝双书幻玉刊未末示击打巧正扑卉扒功扔去甘世艾古节本术可丙左厉石右布夯戊龙平灭轧东卡北占凸卢业旧帅归旦目且叶甲申"
    "叮电号田由只叭史央兄叽叼叫叩叨另叹冉皿凹囚四生矢失乍禾丘付仗代仙们仪白仔他斥瓜乎丛令用甩印尔乐句匆册卯犯外处冬鸟务包饥主"
    "市立冯玄闪兰半汁汇头汉宁穴它讨写让礼训议必讯记永司尼民弗弘出辽奶奴召加皮边孕发圣对台矛纠母幼丝邦式迂刑戎动扛寺吉扣考托老"
    "巩圾执扩扫地场扬耳芋共芒亚芝朽朴机权过臣吏再协西压厌戌在百有存而页匠夸夺灰达列死成夹夷轨邪尧划迈毕至此贞师尘尖劣光当早吁"
    "吐吓虫曲团吕同吊吃因吸吗吆屿屹岁帆回岂则刚网肉年朱先丢廷舌竹迁乔迄伟传乒乓休伍伏优臼伐延仲件任伤价伦份华仰仿伙伪自伊血向"
    "似后行舟全会杀合兆企众爷伞创肌肋朵杂危旬旨旭负匈名各多争色壮冲妆冰庄庆亦刘齐交衣次产决亥充妄闭问闯羊并关米灯州汗污江汛池"
    "汝汤忙兴宇守宅字安讲讳军讶许讹论讼农讽设访诀寻那迅尽导异弛孙阵阳收阶阴防奸如妇妃好她妈戏羽观欢买红驮纤驯约级纪驰纫巡寿弄"
    "麦玖玛形进戒吞远违韧运扶抚坛技坏抠扰扼拒找批址扯走抄贡汞坝攻赤折抓扳抡扮抢孝坎均抑抛投坟坑抗坊抖护壳志块扭声把报拟却抒劫"
    "芙芜苇芽花芹芥芬苍芳严芦芯劳克芭苏杆杠杜材村杖杏杉巫极李杨求甫匣更束吾豆两酉丽医辰励否还尬歼来连轩步卤坚肖旱盯呈时吴助县"
    "里呆吱吠呕园旷围呀吨足邮男困吵串员呐听吟吩呛吻吹呜吭吧邑吼囤别吮岖岗帐财针钉牡告我乱利秃秀私每兵估体何佐佑但伸佃作伯伶佣"
    "低你住位伴身皂伺佛囱近彻役返余希坐谷妥含邻岔肝肛肚肘肠龟甸免狂犹狈角删条彤卵灸岛刨迎饭饮系言冻状亩况床库庇疗吝应这冷庐序"
    "辛弃冶忘闰闲间闷判兑灶灿灼弟汪沐沛汰沥沙汽沃沦汹泛沧没沟沪沈沉沁怀忧忱快完宋宏牢究穷灾良证启评补初社祀识诈诉罕诊词译君灵"
    "即层屁尿尾迟局改张忌际陆阿陈阻附坠妓妙妖姊妨妒努忍劲矣鸡纬驱纯纱纲纳驳纵纷纸纹纺驴纽奉玩环武青责现玫表规抹卦坷坯拓拢拔坪"
    "拣坦担坤押抽拐拖者拍顶拆拎拥抵拘势抱拄垃拉拦幸拌拧拂拙招坡披拨择抬拇拗其取茉苦昔苛若茂苹苗英苟苑苞范直茁茄茎苔茅枉林枝杯"
    "枢柜枚析板松枪枫构杭杰述枕丧或画卧事刺枣雨卖郁矾矿码厕奈奔奇奋态欧殴垄妻轰顷转斩轮软到非叔歧肯齿些卓虎虏肾贤尚旺具味果昆"
    "国哎咕昌呵畅明易咙昂迪典固忠呻咒咋咐呼鸣咏呢咄咖岸岩帖罗帜帕岭凯败账贩贬购贮图钓制知迭氛垂牧物乖刮秆和季委秉佳侍岳供使例"
    "侠侥版侄侦侣侧凭侨佩货侈依卑的迫质欣征往爬彼径所舍金刹命肴斧爸采觅受乳贪念贫忿肤肺肢肿胀朋股肮肪肥服胁周昏鱼兔狐忽狗狞备"
    "饰饱饲变京享庞店夜庙府底疟疙疚剂卒郊庚废净盲放刻育氓闸闹郑券卷单炬炒炊炕炎炉沫浅法泄沽河沾泪沮油泊沿泡注泣泞泻泌泳泥沸沼"
    "波泼泽治怔怯怖性怕怜怪怡学宝宗定宠宜审宙官空帘宛实试郎诗肩房诚衬衫视祈话诞诡询该详建肃录隶帚屉居届刷屈弧弥弦承孟陋陌孤陕"
    "降函限妹姑姐姓妮始姆迢驾叁参艰线练组绅细驶织驹终驻绊驼绍绎经贯契贰奏春帮玷珍玲珊玻毒型拭挂封持拷拱项垮挎城挟挠政赴赵挡拽"
    "哉挺括垢拴拾挑垛指垫挣挤拼挖按挥挪拯某甚荆茸革茬荐巷带草茧茵茶荒茫荡荣荤荧故胡荫荔南药标栈柑枯柄栋相查柏栅柳柱柿栏柠树勃"
    "要柬咸威歪研砖厘厚砌砂泵砚砍面耐耍牵鸥残殃轴轻鸦皆韭背战点虐临览竖省削尝昧盹是盼眨哇哄哑显冒映星昨咧昭畏趴胃贵界虹虾蚁思"
    "蚂虽品咽骂勋哗咱响哈哆咬咳咪哪哟炭峡罚贱贴贻骨幽钙钝钞钟钢钠钥钦钧钩钮卸缸拜看矩毡氢怎牲选适秒香种秋科重复竿段便俩贷顺修"
    "俏保促俄俐侮俭俗俘信皇泉鬼侵禹侯追俊盾待徊衍律很须叙剑逃食盆胚胧胆胜胞胖脉胎勉狭狮独狰狡狱狠贸怨急饵饶蚀饺饼峦弯将奖哀亭"
    "亮度迹庭疮疯疫疤咨姿亲音帝施闺闻闽阀阁差养美姜叛送类迷籽娄前首逆兹总炼炸烁炮炫烂剃洼洁洪洒柒浇浊洞测洗活派洽染洛浏济洋洲"
    "浑浓津恃恒恢恍恬恤恰恼恨举觉宣宦室宫宪突穿窃客诫冠诬语扁袄祖神祝祠误诱诲说诵垦退既屋昼屏屎费陡逊眉孩陨除险院娃姥姨姻娇姚"
    "娜怒架贺盈勇怠癸蚤柔垒绑绒结绕骄绘给绚骆络绝绞骇统耕耘耗耙艳泰秦珠班素匿蚕顽盏匪捞栽捕埂捂振载赶起盐捎捍捏埋捉捆捐损袁捌"
    "都哲逝捡挫换挽挚热恐捣壶捅埃挨耻耿耽聂恭莽莱莲莫莉荷获晋恶莹莺真框梆桂桔栖档桐株桥桦栓桃格桩校核样根索哥速逗栗贾酌配翅辱"
    "唇夏砸砰砾础破原套逐烈殊殉顾轿较顿毙致柴桌虑监紧党逞晒眠晓哮唠鸭晃哺晌剔晕蚌畔蚣蚊蚪蚓哨哩圃哭哦恩鸯唤唁哼唧啊唉唆罢峭峨"
    "峰圆峻贼贿赂赃钱钳钻钾铁铃铅缺氧氨特牺造乘敌秤租积秧秩称秘透笔笑笋债借值倚俺倾倒倘俱倡候赁俯倍倦健臭射躬息倔徒徐殷舰舱般"
    "航途拿耸爹舀爱豺豹颁颂翁胰脆脂胸胳脏脐胶脑脓逛狸狼卿逢鸵留鸳皱饿馁凌凄恋桨浆衰衷高郭席准座症病疾斋疹疼疲脊效离紊唐瓷资凉"
    "站剖竞部旁旅畜阅羞羔瓶拳粉料益兼烤烘烦烧烛烟烙递涛浙涝浦酒涉消涡浩海涂浴浮涣涤流润涧涕浪浸涨烫涩涌悖悟悄悍悔悯悦害宽家宵"
    "宴宾窍窄容宰案请朗诸诺读扇诽袜袖袍被祥课冥谁调冤谅谆谈谊剥恳展剧屑弱陵祟陶陷陪娱娟恕娥娘通能难预桑绢绣验继骏球琐理琉琅捧"
    "堵措描域捺掩捷排焉掉捶赦堆推埠掀授捻教掏掐掠掂培接掷控探据掘掺职基聆勘聊娶著菱勒黄菲萌萝菌萎菜萄菊菩萍菠萤营乾萧萨菇械彬"
    "梦婪梗梧梢梅检梳梯桶梭救曹副票酝酗厢戚硅硕奢盔爽聋袭盛匾雪辅辆颅虚彪雀堂常眶匙晨睁眯眼悬野啪啦曼晦晚啄啡距趾啃跃略蚯蛀蛇"
    "唬累鄂唱患啰唾唯啤啥啸崖崎崭逻崔帷崩崇崛婴圈铐铛铝铜铭铲银矫甜秸梨犁秽移笨笼笛笙符第敏做袋悠偿偶偎偷您售停偏躯兜假衅徘徙"
    "得衔盘舶船舵斜盒鸽敛悉欲彩领脚脖脯豚脸脱象够逸猜猪猎猫凰猖猛祭馅馆凑减毫烹庶麻庵痊痒痕廊康庸鹿盗章竟商族旋望率阎阐着羚盖"
    "眷粘粗粒断剪兽焊焕清添鸿淋涯淹渠渐淑淌混淮淆渊淫渔淘淳液淤淡淀深涮涵婆梁渗情惜惭悼惧惕惟惊惦悴惋惨惯寇寅寄寂宿窒窑密谋谍"
    "谎谐袱祷祸谓谚谜逮敢尉屠弹隋堕随蛋隅隆隐婚婶婉颇颈绩绪续骑绰绳维绵绷绸综绽绿缀巢琴琳琢琼斑替揍款堪塔搭堰揩越趁趋超揽堤提"
    "博揭喜彭揣插揪搜煮援搀裁搁搓搂搅壹握搔揉斯期欺联葫散惹葬募葛董葡敬葱蒋蒂落韩朝辜葵棒棱棋椰植森焚椅椒棵棍椎棉棚棕棺榔椭惠"
    "惑逼粟棘酣酥厨厦硬硝确硫雁殖裂雄颊雳暂雅翘辈悲紫凿辉敞棠赏掌晴睐暑最晰量鼎喷喳晶喇遇喊遏晾景畴践跋跌跑跛遗蛙蛛蜓蜒蛤喝鹃"
    "喂喘喉喻啼喧嵌幅帽赋赌赎赐赔黑铸铺链销锁锄锅锈锋锌锐甥掰短智氮毯氯鹅剩稍程稀税筐等筑策筛筒筏答筋筝傲傅牌堡集焦傍储皓皖粤"
    "奥街惩御循艇舒逾番释禽腊脾腋腔腕鲁猩猬猾猴惫然馈馋装蛮就敦斌痘痢痪痛童竣阔善翔羡普粪尊奠道遂曾焰港滞湖湘渣渤渺湿温渴溃溅"
    "滑湃渝湾渡游滋渲溉愤慌惰愕愣惶愧愉慨割寒富寓窜窝窖窗窘遍雇裕裤裙禅禄谢谣谤谦犀属屡强粥疏隔隙隘媒絮嫂媚婿登缅缆缉缎缓缔缕"
    "骗编骚缘瑟鹉瑞瑰瑙魂肆摄摸填搏塌鼓摆携搬摇搞塘摊聘斟蒜勤靴靶鹊蓝墓幕蓬蓄蒲蓉蒙蒸献椿禁楚楷榄想槐榆楼概赖酪酬感碍碘碑碎碰"
    "碗碌尴雷零雾雹辐辑输督频龄鉴睛睹睦瞄睫睡睬嗜鄙嗦愚暖盟歇暗暇照畸跨跷跳跺跪路跤跟遣蜈蜗蛾蜂蜕嗅嗡嗓署置罪罩蜀幌错锚锡锣锤"
    "锥锦键锯锰矮辞稚稠颓愁筹签简筷毁舅鼠催傻像躲魁衙微愈遥腻腰腥腮腹腺鹏腾腿鲍猿颖触解煞雏馍馏酱禀痹廓痴痰廉靖新韵意誊粮数煎"
    "塑慈煤煌满漠滇源滤滥滔溪溜漓滚溢溯滨溶溺粱滩慎誉塞寞窥窟寝谨褂裸福谬群殿辟障媳嫉嫌嫁叠缚缝缠缤剿静碧璃赘熬墙墟嘉摧赫截誓"
    "境摘摔撇聚慕暮摹蔓蔑蔡蔗蔽蔼熙蔚兢模槛榴榜榨榕歌遭酵酷酿酸碟碱碳磁愿需辖辗雌裳颗瞅墅嗽踊蜻蜡蝇蜘蝉嘛嘀赚锹锻镀舞舔稳熏箕"
    "算箩管箫舆僚僧鼻魄魅貌膜膊膀鲜疑孵馒裹敲豪膏遮腐瘩瘟瘦辣彰竭端旗精粹歉弊熄熔煽潇漆漱漂漫滴漾演漏慢慷寨赛寡察蜜寥谭肇褐褪"
    "谱隧嫩翠熊凳骡缩慧撵撕撒撩趣趟撑撮撬播擒墩撞撤增撰聪鞋鞍蕉蕊蔬蕴横槽樱橡樟橄敷豌飘醋醇醉磕磊磅碾震霄霉瞒题暴瞎嘻嘶嘲嘹影"
    "踢踏踩踪蝶蝴蝠蝎蝌蝗蝙嘿嘱幢墨镇镐镑靠稽稻黎稿稼箱篓箭篇僵躺僻德艘膝膛鲤鲫熟摩褒瘪瘤瘫凛颜毅糊遵憋潜澎潮潭鲨澳潘澈澜澄懂"
    "憔懊憎额翩褥谴鹤憨慰劈履豫缭撼擂操擅燕蕾薯薛薇擎薪薄颠翰噩橱橙橘整融瓢醒霍霎辙冀餐嘴踱蹄蹂蟆螃器噪鹦赠默黔镜赞穆篮篡篷篱"
    "儒邀衡膨雕鲸磨瘾瘸凝辨辩糙糖糕燃濒澡激懒憾懈窿壁避缰缴戴擦藉鞠藏藐檬檐檀礁磷霜霞瞭瞧瞬瞳瞩瞪曙蹋蹈螺蟋蟀嚎赡穗魏簧簇繁徽"
    "爵朦臊鳄癌辫赢糟糠燥懦豁臀臂翼骤藕鞭藤覆瞻蹦嚣镰翻鳍鹰瀑襟璧戳孽警蘑藻攀曝蹲蹭蹬巅簸簿蟹颤靡癣瓣羹鳖爆疆鬓壤馨耀躁蠕嚼嚷"
    "巍籍鳞魔糯灌譬蠢霸露霹躏黯髓赣囊镶瓤罐矗"
)

EXCLUDED_RANGES: Tuple[Tuple[int, int], ...] = (
    (0x0020, 0x007E), (0x00A0, 0x00A3), (0x00A5, 0x00AC), (0x00AE, 0x0107), (0x010A, 0x0113),
    (0x0116, 0x011B), (0x011E, 0x0123), (0x0126, 0x012B), (0x012E, 0x0131), (0x0136, 0x0137),
    (0x0139, 0x013E), (0x0141, 0x0148), (0x0150, 0x0155), (0x0158, 0x015B), (0x015E, 0x0161),
    (0x0164, 0x0165), (0x0168, 0x016B), (0x016E, 0x017E), (0x01A0, 0x01A1), (0x01AF, 0x01B0),
    (0x0218, 0x021B), (0x0237, 0x0237), (0x02BC, 0x02BC), (0x02C6, 0x02C7), (0x02D8, 0x02DD),
    (0x0300, 0x0304), (0x0306, 0x030C), (0x031B, 0x031B), (0x0323, 0x0323), (0x0326, 0x0328),
    (0x03C0, 0x03C0), (0x0401, 0x040C), (0x040E, 0x044F), (0x0451, 0x045C), (0x045E, 0x045F),
    (0x0490, 0x049D), (0x04A0, 0x04A5), (0x04AA, 0x04AB), (0x04AE, 0x04B3), (0x04B6, 0x04BB),
    (0x04C0, 0x04C0), (0x04CF, 0x04D1), (0x04D4, 0x04D9), (0x04DC, 0x04DF), (0x04E2, 0x04E9),
    (0x04EE, 0x04F5), (0x0E3F, 0x0E3F), (0x1E80, 0x1E85), (0x1E9E, 0x1E9E), (0x1EA0, 0x1EF9),
    (0x2013, 0x2014), (0x2016, 0x2016), (0x2018, 0x201A), (0x201C, 0x201E), (0x2020, 0x2022),
    (0x2026, 0x2026), (0x2030, 0x2030), (0x2032, 0x2033), (0x2039, 0x203A), (0x2044, 0x2044),
    (0x2074, 0x2079), (0x2081, 0x2089), (0x20A1, 0x20A1), (0x20A6, 0x20A6), (0x20A8, 0x20AE),
    (0x20B1, 0x20B2), (0x20B4, 0x20B5), (0x20B8, 0x20BA), (0x20BC, 0x20BF), (0x2113, 0x2113),
    (0x2116, 0x2116), (0x2122, 0x2122), (0x2126, 0x2126), (0x212E, 0x212E), (0x2153, 0x2154),
    (0x2190, 0x2199), (0x2202, 0x2202), (0x2205, 0x2206), (0x220F, 0x220F), (0x2211, 0x2212),
    (0x221A, 0x221A), (0x221E, 0x221E), (0x222B, 0x222B), (0x2248, 0x2248), (0x2260, 0x2260),
    (0x2264, 0x2265), (0x24B9, 0x24B9), (0x25A0, 0x25A1), (0x25AA, 0x25AB), (0x25B2, 0x25B9),
    (0x25BC, 0x25C3), (0x25C6, 0x25C7), (0x25CA, 0x25CB), (0x25CF, 0x25CF), (0x25E6, 0x25E6),
    (0x27E8, 0x27E9),
)

_EXCLUDED_CODEPOINTS: frozenset[int] = frozenset(range(0, 128)).union(
    *(range(start, end + 1) for start, end in EXCLUDED_RANGES)
)


def is_excluded_glyph(ch: str) -> bool:
    """Return True if a character is already covered by base font glyphsets or ASCII."""
    return ord(ch) in _EXCLUDED_CODEPOINTS


def get_ks_x_1001_hangul() -> Set[str]:
    """Generate the full KS X 1001 standard Korean Hangul syllables (2,350 syllables)."""
    hangul_chars: Set[str] = set()
    for b1 in range(0xB0, 0xC9):
        for b2 in range(0xA1, 0xFF):
            try:
                hangul_chars.add(bytes([b1, b2]).decode("euc-kr"))
            except UnicodeDecodeError:
                pass
    return hangul_chars


def get_hiragana() -> Set[str]:
    """Return full standard Hiragana unicode block (U+3041 to U+3096)."""
    return {chr(cp) for cp in range(0x3041, 0x3097)}


def get_katakana() -> Set[str]:
    """Return full standard Katakana unicode block (U+30A1 to U+30FA) plus prolonged mark."""
    chars = {chr(cp) for cp in range(0x30A1, 0x30FB)}
    chars.update({"\u30FC", "\u3099", "\u309A", "\u30FB"})
    return chars


def get_cjk_punctuation_and_symbols() -> Set[str]:
    """Return CJK punctuation, fullwidth ASCII, and typographic symbols."""
    symbols: Set[str] = {chr(cp) for cp in range(0x3000, 0x3040)}
    symbols.update(chr(cp) for cp in range(0xFF01, 0xFF5F))
    symbols.update("ĀāĒēĪīŌōŪūȲȳ")
    symbols.update("♡♥❤★☆✧✩✪✮✿❀❅♪♫♬♩✦♭♯♱⚔☠♀♂♛⋆─┼╤╦╯✓✕°±×÷…•–—’‘”“")
    return symbols


def harvest_catalog_strings(cache_path: str) -> Set[str]:
    """Recursively traverse a JSON file and extract all unique characters."""
    unique_chars: Set[str] = set()
    if not os.path.exists(cache_path):
        _LOGGER.warning("Catalog cache file not found: %s", cache_path)
        return unique_chars

    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data: Union[Dict[str, object], List[object]] = json.load(f)
    except Exception as err:
        _LOGGER.error("Failed to parse catalog JSON from %s: %s", cache_path, err)
        return unique_chars

    def _extract(node: object) -> None:
        if isinstance(node, str):
            unique_chars.update(node)
        elif isinstance(node, dict):
            for k, v in node.items():
                _extract(k)
                _extract(v)
        elif isinstance(node, list):
            for item in node:
                _extract(item)

    _extract(data)
    _LOGGER.info("Harvested %d unique characters from %s", len(unique_chars), cache_path)
    return unique_chars


def harvest_music_assistant_library(db_path: str) -> Set[str]:
    """Extract all unique characters from Music Assistant SQLite database."""
    chars: Set[str] = set()
    if not os.path.exists(db_path):
        _LOGGER.warning("Music Assistant library.db not found: %s", db_path)
        return chars

    try:
        uri = f"file:{os.path.abspath(db_path)}?mode=ro&immutable=1"
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn:
            for row in conn.execute(
                "SELECT name FROM tracks UNION SELECT name FROM artists "
                "UNION SELECT name FROM albums UNION SELECT name FROM playlists"
            ):
                if row[0]:
                    chars.update(row[0])
        _LOGGER.info("Harvested %d unique characters from library database: %s", len(chars), db_path)
    except Exception as err:
        _LOGGER.error("Failed to harvest from library database %s: %s", db_path, err)
    return chars


def is_hangul(ch: str) -> bool:
    """Return True if a character falls in Hangul Syllables or Jamo ranges."""
    cp = ord(ch)
    return (0xAC00 <= cp <= 0xD7AF) or (0x1100 <= cp <= 0x11FF) or (0x3130 <= cp <= 0x318F)


def write_yaml_glyphs(glyphs: Set[str], out_path: str, chunk_size: int = 50) -> None:
    """Write a set of glyphs to a formatted YAML list."""
    sorted_chars = sorted(ch for ch in glyphs if not is_excluded_glyph(ch))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# Automatically generated by generate_font_glyphsets.py\n")
        f.write(f"# Total unique glyphs: {len(sorted_chars)}\n")
        for i in range(0, len(sorted_chars), chunk_size):
            chunk = "".join(sorted_chars[i : i + chunk_size])
            escaped = chunk.replace("\\", "\\\\").replace('"', '\\"')
            f.write(f'  - "{escaped}"\n')
    _LOGGER.info("Wrote %d glyphs to %s", len(sorted_chars), out_path)


def partition_glyphs(
    candidates: Set[str],
    font_jp_path: str,
    font_sc_path: str,
    font_kr_path: str,
) -> Tuple[Set[str], Set[str], Set[str]]:
    """Partition characters into disjoint sets supported by JP, SC, and KR fonts."""
    face_jp = freetype.Face(font_jp_path) if freetype and os.path.exists(font_jp_path) else None
    face_sc = freetype.Face(font_sc_path) if freetype and os.path.exists(font_sc_path) else None
    face_kr = freetype.Face(font_kr_path) if freetype and os.path.exists(font_kr_path) else None

    jp_glyphs: Set[str] = set()
    sc_glyphs: Set[str] = set()
    kr_glyphs: Set[str] = set()

    for ch in candidates:
        if is_excluded_glyph(ch):
            continue
        cp = ord(ch)
        if is_hangul(ch):
            if face_kr is None or face_kr.get_char_index(cp) != 0:
                kr_glyphs.add(ch)
        elif face_jp is not None and face_jp.get_char_index(cp) != 0:
            jp_glyphs.add(ch)
        elif face_sc is not None and face_sc.get_char_index(cp) != 0:
            sc_glyphs.add(ch)
        elif face_jp is None and face_sc is None:
            jp_glyphs.add(ch)

    return jp_glyphs, sc_glyphs, kr_glyphs


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point for font glyphset generation."""
    default_out = str(Path(__file__).resolve().parent.parent / "firmware" / "fonts")
    parser = argparse.ArgumentParser(description="Generate comprehensive font glyph sets for Argus-7.")
    parser.add_argument(
        "--cache", type=str,
        default=os.path.expanduser("~/homeassistant/.storage/mass_catalog_cache.json"),
        help="Path to Music Assistant catalog cache JSON",
    )
    parser.add_argument(
        "--db", type=str,
        default=os.path.expanduser("~/musicassistant/data/library.db"),
        help="Path to Music Assistant library.db SQLite database",
    )
    parser.add_argument(
        "--font-jp", type=str,
        default=os.path.expanduser("~/esphome/config/.esphome/font/Noto+Sans+JP@400@False@v1.ttf"),
        help="Path to Noto Sans JP TTF font file",
    )
    parser.add_argument(
        "--font-sc", type=str,
        default=os.path.expanduser("~/esphome/config/.esphome/font/Noto+Sans+SC@400@False@v1.ttf"),
        help="Path to Noto Sans SC TTF font file",
    )
    parser.add_argument(
        "--font-kr", type=str,
        default=os.path.expanduser("~/esphome/config/.esphome/font/Noto+Sans+KR@400@False@v1.ttf"),
        help="Path to Noto Sans KR TTF font file",
    )
    parser.add_argument(
        "--out-dir", type=str, default=default_out,
        help="Destination directory for generated YAML glyph files",
    )
    args = parser.parse_args(argv)

    all_candidates: Set[str] = set(JOYO_KANJI)
    all_candidates.update(JINMEIYO_KANJI)
    all_candidates.update(HANZI_TIER1)
    all_candidates.update(get_hiragana())
    all_candidates.update(get_katakana())
    all_candidates.update(get_cjk_punctuation_and_symbols())
    all_candidates.update(get_ks_x_1001_hangul())
    all_candidates.update(harvest_catalog_strings(args.cache))
    all_candidates.update(harvest_music_assistant_library(args.db))

    jp_glyphs, sc_glyphs, hangul_glyphs = partition_glyphs(
        all_candidates, args.font_jp, args.font_sc, args.font_kr
    )
    for glyph_set, fname in (
        (jp_glyphs, "font_glyphs_cjk.yaml"),
        (sc_glyphs, "font_glyphs_sc.yaml"),
        (hangul_glyphs, "font_glyphs_hangul.yaml"),
    ):
        write_yaml_glyphs(glyph_set, os.path.join(args.out_dir, fname))

    _LOGGER.info("Successfully generated font glyph sets.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
