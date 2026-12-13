"""Write ../final/failure_examples.md: counts by failure type + 5 worked examples.
Type assigned per (tool, scenario) group after manually reading one representative trajectory of each group."""
import json
from collections import Counter
from pathlib import Path
OUT = Path(__file__).resolve().parents[2] / "final"
C = json.loads((OUT / "failure_candidates.json").read_text())
W, L, M = "wrong tool chosen", "tool logic wrong", "output misused"
TYPE = {("like_feed_transactions_with_contacts", "df61dc5"): L, ("refund_last_approved_venmo_request", "530b157"): L,
        ("spotify_rank_songs_across_libraries", "50e1ac9"): M, ("get_venmo_transactions_with_parties", "df61dc5"): M,
        ("venmo_total_with_contacts", "23cf851"): W, ("export_spotify_songs_to_csv", "3ab5b8b"): W,
        ("export_spotify_songs_to_csv", "d4e9306"): W, ("unfollow_spotify_artists_not_in_liked_songs", "d4e9306"): W,
        ("get_least_recommended_artist", "d4e9306"): W, ("get_most_played_song_by_artist", "396c5a2"): W,
        ("most_played_song_by_artist", "396c5a2"): W, ("get_most_played_song_by_artist", "50e1ac9"): W,
        ("remove_spotify_songs_before_year", "4ec8de5"): W, ("remove_old_songs_from_spotify", "4ec8de5"): W,
        ("remove_songs_by_release_year", "4ec8de5"): W, ("get_oldest_released_song", "4ec8de5"): W,
        ("get_oldest_released_song", "6171bbc"): W, ("accept_pending_venmo_requests", "4fab96f"): W,
        ("add_comment_and_like_venmo_payments", "df61dc5"): W,
        ("like_feed_transactions_with_relatives_on_day", "383cbac"): W, ("like_feed_transactions_with_contacts", "383cbac"): W}
def cond(run):
    for k, v in [("frontiermaker", "Frontier-maker"), ("selfmaker", "Self-maker"), ("unverified", "Unverified")]:
        if k in run: return v
    return run
cnt, by_cond = Counter(), Counter()
for c in C:
    t = TYPE.get((c["tools_called"][0], c["task_id"].rsplit("_", 1)[0]), "unclassified")
    cnt[t] += 1; by_cond[(cond(c["run"]), t)] += 1
conds = sorted({cond(c["run"]) for c in C})
types = [W, L, M] + (["unclassified"] if cnt["unclassified"] else [])
md = ["# Failure examples: tool called, ran without error, task still failed", "",
      f"Source: dev runs with the 40-task toolboxes, nucleus decoding, seeds 1-3 ({len(C)} task-runs where an offered "
      "tool was called, no call raised an exception, and evaluation failed). Each (tool, scenario) group was classified "
      "by reading one representative trajectory; all runs in the group get that label.", "",
      "| type | " + " | ".join(conds) + " | total |", "|---|" + "---|" * (len(conds) + 1)]
for t in types:
    md.append(f"| {t} | " + " | ".join(str(by_cond[(c, t)]) for c in conds) + f" | {cnt[t]} |")
md += ["", "## Five examples", ""]
EX = [
 ("Frontier-maker", "df61dc5_1", L, "Like all the venmo transactions of the ongoing year to and from my roommates.",
  "`like_feed_transactions_with_contacts(email, date_start='2023-01-01', date_end='2023-12-31', relationship='roommate')` "
  "then `complete_task()`.",
  "The tool only scans the Venmo *social feed*, so it misses most of the user's own transactions with roommates. "
  "Re-running it by hand with the correct arguments liked only 2 transactions and the check still fails "
  "(\"set of updated transaction ids match exactly\"). The tool passed the execution test on its source task but is wrong for this request."),
 ("Frontier-maker", "530b157_1", L, "Kristin paid for my grocery recently ... Send them the owed money with a description note "
  "\"Groceries\" as per my phone text conversation, and then send them a phone text message, \"It is done.\".",
  "`refund_last_approved_venmo_request(email, person_name='Kristin', status='approved', description='Groceries')`.",
  "The tool hard-wires the policy \"pay back the most recent approved request\". It paid back a $54 \"Computer Software\" "
  "request instead of the amount in the text thread, and it sends no text message. 4 requirements failed."),
 ("Frontier-maker", "4ec8de5_3", W, "How many songs from across my spotify song and album libraries were released before this year?",
  "`remove_old_songs_from_spotify(..., from_library=True, from_playlists=False, dry_run=True)` and "
  "`len(result['removed_from_library'])` as the answer.",
  "BM25 retrieved a *deletion* helper for a *counting* question. The agent repurposed it through `dry_run`, and the count "
  "covered only the song library, not the album library. Wrong answer."),
 ("Unverified", "d4e9306_1", W, "Follow artists of all the songs and albums I have ever liked on Spotify.",
  "`unfollow_spotify_artists_not_in_liked_songs(access_token=token)` and then complete.",
  "The retrieved tool does the opposite operation (unfollow), and the agent called it as if it would follow. No artist was "
  "followed. The lexical overlap (\"artists\", \"liked songs\") is enough for BM25 to surface it."),
 ("Frontier-maker", "50e1ac9_1", M, "Give me a comma-separated list of top 4 most played r&b song titles from across my "
  "Spotify song, album and playlist libraries.",
  "`spotify_rank_songs_across_libraries(..., sort_by='play_count', mode='highest', top_n=20)`, then filter on "
  "`'R&B' in song.get('genres', [])`.",
  "The tool is right for the ranking part but has no genre parameter. The agent filtered on a field the tool's output "
  "does not have (`genres`), got an empty list, and submitted \"No R&B songs found in your top played songs\" as the answer."),
]
for i, (c, tid, t, ins, call, why) in enumerate(EX, 1):
    md += [f"**{i}. {t}** ({c}, `{tid}`)", f"- Task: {ins}", f"- Tool use: {call}", f"- Why it failed: {why}", ""]
(OUT / "failure_examples.md").write_text("\n".join(md))
print("\n".join(md[:14]))
