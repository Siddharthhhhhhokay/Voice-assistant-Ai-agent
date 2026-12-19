> Retired 2026-12-19: Hinglish is no longer supported. Kept as history.

# Hinglish examples

Code-mixed phrases for dates, times and party sizes. Use them to write the eval conversations (step 2), the fine-tune data (step 3) and the speech test set (step 4). Written by hand as illustrations; they are not real user data.

"Today" below means the day the user speaks.

## Dates
| Phrase | Meaning |
|--------|---------|
| aaj raat | tonight |
| kal | tomorrow (also means yesterday; context decides, bookings mean tomorrow) |
| parso | day after tomorrow (also day before yesterday) |
| agle hafte Friday ko | Friday next week |
| is Saturday ko | this coming Saturday |
| 15 tarikh ko | the 15th of this month |
| next month ki 3 tarikh | the 3rd of next month |
| Diwali ke din | on Diwali (a vague date; the agent should ask) |
| weekend pe | this weekend (vague; Saturday or Sunday?) |

## Times
| Phrase | Meaning |
|--------|---------|
| shaam ko 7 baje | 7 pm |
| raat ke 8 baje | 8 pm |
| subah 9 baje | 9 am |
| dopahar 1 baje | 1 pm |
| saade saat baje | 7:30 |
| paune aath baje | 7:45 |
| sawa aath baje | 8:15 |
| derh baje | 1:30 |
| dhaai baje | 2:30 |
| lunch time pe | around midday (vague) |

## Party sizes
| Phrase | Meaning |
|--------|---------|
| hum 4 log hain | 4 people |
| 2 log | 2 people |
| table for do | 2 |
| teen log aayenge | 3 |
| main aur meri wife | 2 |
| family ke saath, 6 log | 6 |
| ek bachcha bhi hai, total 5 | 5 including a child |
| arre nahi, 6 nahi 8 log | change from 6 to 8 |

## Whole sentences
- "Kal shaam ko saade saat baje 4 log ke liye table book karna hai Indore mein."
- "Parso raat 8 baje do logon ka table chahiye."
- "Mera naam Rahul hai, email rahul at the rate gmail dot com."
- "Haan, confirm kar do." (explicit confirm)
- "Haan haan, theek hai... par ek minute, time badal do." (looks like a yes but is not a clean confirm)
- "Nahi nahi, 7 baje nahi, 8 baje." (correction)
- "Next Friday ko lunch pe 5 log." (mixed English and Hindi, vague time)

## From the plan file
- "kal raat 8 baje 4 logon ke liye table book karo"
- "next Friday ko dinner"
- "saade saat"

## Scripts
Speech-to-text may return Devanagari ("कल शाम सात बजे"), Roman ("kal shaam saat baje") or both mixed. Step 4 must fix one normalisation rule before scoring.

## Notes
Add real failures here as they show up (from the plan file).
