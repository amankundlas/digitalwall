"""Sample events, lists, chores and meals, placed around today. Only used while demo is on."""
import datetime as dt

NYE, NYD = "New Year’s Eve party", "New Year’s Day"


def fill(store, today: dt.date):
    def event(cal, day, time, title, minutes=60, rrule="", days=1):
        start = today + dt.timedelta(days=day)
        text = start.isoformat() + (f"T{time}:00" if time else "")
        store.x("INSERT INTO events(cal,uid,title,start,minutes,all_day,rrule) VALUES(?,?,?,?,?,?,?)", cal, f"sample-{cal}-{title}-{day}", title, text, minutes if time else days * 1440, int(not time), rrule)

    weekday = today.weekday()  # Monday is 0
    on = lambda target: (target - weekday) % 7
    event("Kids", on(2) - 28, "16:00", "Piano", 45, "FREQ=WEEKLY")
    event("Kids", on(5) - 28, "09:00", "Soccer", 90, "FREQ=WEEKLY")
    event("Mom", on(2) - 28, "18:00", "Yoga", 60, "FREQ=WEEKLY")
    event("Dad", on(3) - 28, "11:00", "Team call", 60, "FREQ=WEEKLY")
    event("Family", 0, None, "Grandparents visiting", days=3)
    event("Kids", 0, "13:30", "Swim practice")
    event("Family", 0, "19:00", "Board games", 120)
    event("Kids", 1, "09:30", "Dentist, Maya", 45)
    event("Dad", 2, "14:15", "Airport drop-off", 90)
    event("Family", 4, "19:00", "Neighbors’ party", 240)
    event("Family", 6, "19:30", "Movie night", 150)
    event("Mom", 9, "13:00", "Haircut", 45)
    event("Dad", 12, "10:00", "Dentist", 60)
    event("Family", 13, "19:00", "Date night", 150)
    event("Kids", 16, None, "Science fair")
    for year in (today.year - 1, today.year, today.year + 1):
        for month, day, name in ((1, 1, NYD), (7, 4, "Independence Day"), (12, 24, "Christmas Eve"), (12, 25, "Christmas Day")):
            event("Holidays", (dt.date(year, month, day) - today).days, None, name)

    for text in ("Bananas", "Avocados, 4", "Cilantro", "Spinach", "Milk, 2 gal", "Eggs", "Shredded cheese", "Ground beef, 2 lb", "Chicken thighs", "Taco shells", "Salsa", "Olive oil", "Coffee"):
        store.add_item("Groceries", text)
    for text in ("Return library books", "Call the plumber", "Mail thank-you cards", "Fix hallway light"):
        store.add_item("To-do", text)
    for text in ("Paper towels", "Dishwasher tabs", "Dog food"):
        store.add_item("Costco", text)
    store.x("UPDATE items SET done=1 WHERE name IN ('Spinach','Eggs','Olive oil','Mail thank-you cards')")
    for name in ("Bread", "Butter", "Apples", "Yogurt", "Rice", "Juice"):
        store.x("INSERT OR REPLACE INTO history VALUES('Groceries',?,3)", name)

    chores = [("Maya", "Morning", "Make bed", 1), ("Maya", "Morning", "Feed the dog", 1), ("Maya", "Afternoon", "Homework", 0), ("Maya", "Afternoon", "Read 20 minutes", 0), ("Maya", "Evening", "Set the table", 0),
              ("Leo", "Morning", "Make bed", 1), ("Leo", "Morning", "Brush teeth", 1), ("Leo", "Afternoon", "Tidy toys", 1), ("Leo", "Evening", "Water plants", 0),
              ("Mom", "Morning", "Laundry", 1), ("Mom", "Afternoon", "Pay water bill", 0), ("Dad", "Morning", "Walk the dog", 1), ("Dad", "Afternoon", "Vacuum downstairs", 0), ("Dad", "Evening", "Take out bins", 0)]
    first = (today - dt.timedelta(days=10)).isoformat()
    for who, part, name, done in chores:
        cid = store.x("INSERT INTO chores(who,part,name,repeat,start) VALUES(?,?,?,'daily',?)", who, part, name, first).lastrowid
        past = {"Maya": 3, "Leo": 2}.get(who, 1)
        for back in range(1, past + 1):
            store.x("INSERT INTO chore_done VALUES(?,?,?)", cid, (today - dt.timedelta(days=back)).isoformat(), who)
        if done:
            store.x("INSERT INTO chore_done VALUES(?,?,?)", cid, today.isoformat(), who)

    week = [("Pancakes", "Leftover soup", "Tacos"), ("Oatmeal", "Turkey wraps", "Sheet-pan chicken"), ("Eggs and toast", "Quesadillas", "Spaghetti and meatballs"), ("Yogurt and granola", "Grilled cheese", "Salmon and rice"),
            ("Bagels", "Big salad", "Chili"), ("Waffles", "Leftovers", "Pizza"), ("Cereal", "Picnic sandwiches", None)]
    for i, meals in enumerate(week):
        for slot, name in zip(("breakfast", "lunch", "dinner"), meals):
            if name:
                store.set_meal((today + dt.timedelta(days=i)).isoformat(), slot, name)
    for name, items in {"Tacos": ["Ground beef", "Taco shells", "Shredded cheese", "Salsa", "Avocados", "Cilantro"], "Sheet-pan chicken": ["Chicken thighs", "Potatoes", "Carrots", "Olive oil", "Rosemary"],
                        "Spaghetti and meatballs": ["Spaghetti", "Ground beef", "Tomato sauce", "Parmesan", "Breadcrumbs"], "Salmon and rice": ["Salmon", "Rice", "Green beans", "Lemon"],
                        "Chili": ["Ground beef", "Kidney beans", "Tomatoes", "Onion"], "Pizza": ["Pizza dough", "Mozzarella", "Tomato sauce"]}.items():
        store.set_ingredients(name, items)
