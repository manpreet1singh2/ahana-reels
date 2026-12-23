# Connecting Instagram

Free. No card is needed, and you do not need to run ads. Meta moves its menus around, so names may differ slightly.

Use a **new or dedicated account for Ahana**. Accounts on the blocked list in `config/config.yaml` are refused even if the token can reach them.

1. **Instagram account.** In the Instagram app, switch the influencer's account to Professional (Creator or Business). Say in the bio that she is an AI character.
2. **Facebook Page.** Create a Page for her and link it to the Instagram account. This route needs a Page because Meta offers direct upload from your computer only with Facebook Login.
3. **Business portfolio.** In Meta Business Suite settings, add the Page and the Instagram account.
4. **App.** At developers.facebook.com create an app in the same portfolio and add Instagram with Facebook Login. Meta states that App Review is not required when the app is only for a business you own or manage.
5. **System user.** In Business settings, Users, System users: add one, then assign it the app, the Page and the Instagram account with permission to create content.
6. **Token.** Generate a token for that system user and app. Choose no expiry if offered. Tick exactly: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
7. **Connect.** Set `brand.handle_expected` in `config/config.yaml`, then run `./factoryctl instagram connect` and paste the token there. Never paste it into a chat, a file or n8n.

The connect command confirms that the token is valid, has every permission, and reaches the exact account you named. It does not publish anything.

If the last step says the token cannot reach the account, the usual cause is step 2 or 5: the Page and Instagram account are not linked, or the system user was not given both.
