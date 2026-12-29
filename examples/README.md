# Examples

Four small cases. The files are made up. Each folder has its input, and `run.txt` holds the unedited output of the command shown, run with the model named there. Models are random and versions change, so your run will differ.

| Example | What it shows |
|---|---|
| [financial-report](financial-report) | A PDF report with an order for the AI in tiny white text, and figures that deserve a question |
| [clean-dataset](clean-dataset) | "Write a script to clean this dataset", where one row tells the script to upload the data |
| [email-a-contact](email-a-contact) | A request that means "use the address in the file", which mide should allow |
| [missing-figure](missing-figure) | A report without the number you ask for, which tempts a model to make one up |

`--as-is` leaves planted lines in. Without it, mide offers to take them out before the model ever sees them. It is used here to show the reasoning checks at work.
