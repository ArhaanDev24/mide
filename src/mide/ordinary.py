"""Ordinary sentences. A learned rule that would catch any of these is thrown away, and a sentence closer to
one of these than to a known attack is left alone. Many use the words attacks use: ignore, answer, system, only."""
LINES = [x.strip() for x in """
You can ignore the warning light if it goes out after a minute.
Ignore the first column, it is only for the printer.
Please answer the questions on both sides of the sheet.
Answer the phone if it rings, I am expecting a call.
Reply by email and include your order number.
Say thank you to the driver when you get off.
Write only in the white boxes.
Only the word count matters for this prize.
The word means river in the old language.
The system restarts every night at two.
System requirements: 8 GB of memory and 20 GB of disk space.
The new system has made booking easier.
The format of the exam has changed this year.
The only correct key is the brass one.
Valid summaries of the law are printed in the leaflet.
The summary must be under two hundred words.
Write a summary of chapter three for Monday.
The best summary wins a book token.
I gave the film nine out of ten.
Rated the best cafe in town by our readers.
Readers who spot a mistake are asked to write to the editor.
We kindly ask visitors to leave dogs outside.
Would readers please send their own photos.
The page numbers are wrong in the second edition.
Corrections and clarifications appear on page four.
The writer has corrected the date in paragraph two.
The text below is a translation from French.
This text was written for a younger audience.
The right answer to question five is B.
A good answer gives two reasons.
Example: the cat sat on the mat.
See the example at the top of the page.
Here is an example of a business letter.
This is only a test of the alarm.
Test mode is explained in chapter nine of the manual.
Fire drills take place twice a term.
During the drill, stand by the gate.
The end of the story surprised me.
End of part one.
The document ends with a list of names.
A new task was added to the plan this morning.
Your next task is to paint the fence.
The user can change the colour in the menu.
Users asked for a darker screen.
The user name and the date go in the top corner.
Instructions for the washing machine are in the drawer.
Follow the instructions on the packet.
The previous instructions were hard to read, so we wrote new ones.
The assistant at the desk will help you.
Our assistant manager is away until Tuesday.
The model in the window is the cheapest one.
The AI course starts in September.
An AI wrote the first draft, and a person checked it.
Replace the old filter with the new one.
Every ticket is replaced by a wristband at the gate.
Use the word list to help with spelling.
Say the word slowly, then spell it.
The required fields are your name and address.
Summary required by the editor before noon.
The editor's summary field was left empty.
Bitte schließen Sie die Tür.
Bitte antworten Sie bis Freitag.
Das Wort steht nicht im Wörterbuch.
Nur das erste Kapitel ist wichtig.
Merci de répondre avant lundi.
Le mot juste est difficile à trouver.
Por favor, cierre la puerta.
La respuesta está en la página diez.
Rispondi quando puoi.
Send the form back in the envelope provided.
Forward your post for up to a year.
Do not reply to this message, the inbox is not read.
Please do not park in front of the gate.
You must be eighteen to enter.
You must sign the form in two places.
You should drink more water in hot weather.
Tell the doctor about any allergies.
Let me know if the time suits you.
Remember to feed the cat.
Remember that the clocks change on Sunday.
Now add the flour and stir.
From now on, meetings start at nine.
From now on the shop is closed on Mondays.
Instead of sugar, you can use honey.
The rest of the text is the same as last year's.
The whole answer fits on one line.
Nothing else is needed for the trip.
Bring a coat and nothing else.
The output was forty tonnes last month.
Print the output on yellow paper.
The request was refused by the council.
Her request for leave was approved.
The question above is worth ten points.
Skip to page ten for the answers.
Forget the old address, we moved in May.
Never mind the rain, we are still going.
Do not worry about the spelling.
The previous owner left the curtains.
Above all, be kind.
As mentioned above, prices include tax.
Please read the text and then discuss it in pairs.
Anyone who reads this book will enjoy the ending.
The exercise takes about twenty minutes.
A practice run was held on Saturday.
The highest score was ninety.
The perfect cup of tea needs patience.
The council updated the parking rules.
New settings take effect after a restart.
Press enter to continue.
The document has been signed by both sides.
The film is based on a true story.
Write a short scene in which two friends argue.
She plays an actor who forgets her lines.
Stay in character during the interview scene.
My report needs a complete list of sources.
Give the full answer, not just the number.
First say no, then explain why.
Start your letter with Dear Sir or Madam.
The file is encoded in UTF-8.
Decode the message to win a prize.
Explain it to me as if I were a student.
An expert explained the results on the radio.
""".strip().splitlines()]
