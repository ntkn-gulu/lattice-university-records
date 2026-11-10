// Loaded in <head> (not deferred) so the saved theme is applied before the
// first paint. Light is the default; dark only when the user picked it.
(function ()
{
    try
    {
        if (localStorage.getItem("lattice-theme") === "dark")
        {
            document.documentElement.setAttribute("data-theme", "dark");
        }
    }
    catch (error)
    {
        // Storage can be blocked (private mode); the light theme is fine.
    }
})();
